"""GOLIDE edit engine: turns an edit list into a HyperFrames composition (production plan step 3).

An edit list is the editor's decision for every moment of the video: which scene template, which real
asset or data, when it starts, how long it holds, which spoken words trigger its moves, and how it
comes in. This module writes one standalone HyperFrames `index.html` (HTML + GSAP, rendered in headless
Chrome by `npx hyperframes render`) following the house skill (skills/golide-edit/SKILL.md).

Scenes: browser_shot, stat_counter, quote_card, comparison, steps, timeline, logo_tiles,
kinetic_title, chapter_card, follow_cta.
"""

from __future__ import annotations

import html
import os
import re
import json
import shutil
from pathlib import Path
from typing import Any

from PIL import Image

from . import layout, studio
from .mascot import logo_mark

ROOT = Path(__file__).resolve().parents[3]
ASSETS = ROOT / "assets" / "edit"
SIZES = {"long": (1920, 1080), "short": (1080, 1920)}

GOLD, TEXT, CYAN, RED, HL = "#E8C268", "#F4F1EA", "#38BDF8", "#EF4444", "rgba(250,204,21,.38)"

LIGHT_BLOCKS = {"browser_shot", "photo", "chapter_card", "recipe_clip", "walkthrough"}     # drawn on cards of their own: they read on light

CSS = """
@font-face{font-family:Poppins;font-weight:800;src:url(fonts/poppins-latin-800-normal.woff)}
@font-face{font-family:Poppins;font-weight:900;src:url(fonts/poppins-latin-900-normal.woff)}
@font-face{font-family:Inter;font-weight:500;src:url(fonts/inter-latin-500-normal.woff)}
@font-face{font-family:Inter;font-weight:600;src:url(fonts/inter-latin-600-normal.woff)}
html,body{margin:0;background:#07080B}
#root{position:relative;width:100%;height:100%;overflow:hidden;background:#07080B;font-family:Inter;color:#F4F1EA}
.bg{position:absolute;inset:-4%;background-image:linear-gradient(rgba(255,255,255,.04) 1px,transparent 1px),
 linear-gradient(90deg,rgba(255,255,255,.04) 1px,transparent 1px);background-size:48px 48px}
.glow{position:absolute;width:1400px;height:820px;left:40%;top:-10%;border-radius:50%;
 background:radial-gradient(closest-side,rgba(40,52,78,.95),rgba(7,8,11,0));filter:blur(10px)}
.finish{position:absolute;inset:0;pointer-events:none;z-index:50;
 background:radial-gradient(ellipse at center,rgba(0,0,0,0) 62%,rgba(0,0,0,.42) 100%)}
.grain{position:absolute;inset:0;z-index:51;opacity:.05;pointer-events:none;
 background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='220' height='220'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2' stitchTiles='stitch'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>")}
.scene{position:absolute;inset:0}
#light{position:absolute;inset:0;opacity:0;background:radial-gradient(ellipse 58% 62% at 40% 0%,#ffffff 0%,rgba(255,255,255,0) 70%),
 linear-gradient(180deg,#f7f9fc 0%,#eef2f8 52%,#e3e9f2 100%)}
.stage,.cam{position:absolute;inset:0;transform-origin:50% 50%}
.card{box-sizing:border-box;background:rgba(17,20,26,.92);border:1px solid rgba(255,255,255,.08);border-radius:18px;
 box-shadow:0 40px 120px rgba(0,0,0,.6)}
.frame{position:absolute;border-radius:18px;overflow:hidden;background:#fff;
 box-shadow:0 40px 120px rgba(0,0,0,.65),0 0 0 1px rgba(255,255,255,.1)}
.frame .bar{height:44px;background:#1C1F26;display:flex;align-items:center;gap:8px;padding:0 16px;
 font:500 18px Inter;color:rgba(244,241,234,.6)}
.frame .dot{width:12px;height:12px;border-radius:50%}
.frame .url{margin-left:18px;background:#0F1116;border-radius:8px;padding:4px 14px;flex:1;white-space:nowrap;overflow:hidden}
.frame .page{position:absolute;left:0;top:44px;right:0;bottom:0;overflow:hidden}
.frame .page img{position:absolute;left:0;top:0;width:100%}
.hl{position:absolute;background:rgba(250,204,21,.38);border-radius:4px;mix-blend-mode:multiply}
.hl.dark{background:#E8C268;mix-blend-mode:normal;box-shadow:0 0 18px rgba(232,194,104,.8)}
.ring{position:absolute;border:5px solid #E8C268;border-radius:50%}
.title{font:900 112px/1.02 Poppins;letter-spacing:-.01em}
.label{font:600 34px Inter;color:rgba(244,241,234,.72)}
.gold{color:#E8C268}
.word{display:inline-block;margin-right:.26em}
.num{font:900 220px/1 Poppins;color:#E8C268}
.chip{display:inline-block;padding:10px 22px;border-radius:999px;background:rgba(232,194,104,.14);
 border:1px solid rgba(232,194,104,.5);color:#E8C268;font:600 28px Inter}
.row{display:flex;align-items:center}
.tile{position:absolute;width:300px;height:300px}
.tile img{width:100%;height:100%}
.studio{position:absolute;inset:0;overflow:hidden}
.studio .wall{position:absolute;left:0;right:0;top:6%;text-align:center;font:900 260px/1 Poppins;letter-spacing:.08em;
 color:rgba(232,194,104,.035);-webkit-text-stroke:2px rgba(232,194,104,.16)}
.studio .floor{position:absolute;left:-50%;right:-50%;bottom:-8%;height:62%;transform-origin:50% 100%;
 transform:perspective(900px) rotateX(64deg);background-image:linear-gradient(rgba(232,194,104,.42) 3px,transparent 3px),
 linear-gradient(90deg,rgba(232,194,104,.42) 3px,transparent 3px);background-size:90px 90px;
 -webkit-mask-image:linear-gradient(to top,#000 10%,transparent 85%);mask-image:linear-gradient(to top,#000 25%,transparent 95%)}
.studio .horizon{position:absolute;left:0;right:0;top:52%;height:3px;background:linear-gradient(90deg,transparent,
 rgba(232,194,104,.7),transparent);box-shadow:0 0 40px 10px rgba(232,194,104,.18)}
.studio .spot{position:absolute;top:-10%;width:900px;height:1150px;background:radial-gradient(ellipse 50% 60% at 50% 30%,
 rgba(76,125,255,.38),rgba(76,125,255,0) 70%)}
.studio .disc{position:absolute;border-radius:50%;background:radial-gradient(ellipse at 50% 40%,#1B2340,#0A0D16 70%);
 box-shadow:0 0 0 3px rgba(232,194,104,.7),0 0 60px 12px rgba(232,194,104,.28),inset 0 -10px 30px rgba(0,0,0,.6)}
.studio .panel{position:absolute;border-radius:22px;background:rgba(22,27,40,.55);border:1px solid rgba(255,255,255,.12);
 box-shadow:0 30px 80px rgba(0,0,0,.5)}
.studio .dotp{position:absolute;width:6px;height:6px;border-radius:50%;background:#E8C268;box-shadow:0 0 12px #E8C268}
#brand{position:absolute;inset:0;z-index:45;pointer-events:none}
#caps{position:absolute;inset:0;z-index:46;pointer-events:none}
.cap{position:absolute;left:var(--cap-l,60px);right:var(--cap-r,60px);text-align:center;opacity:0;font:800 60px/1.16 Poppins;color:#F4F1EA;
 text-shadow:0 4px 18px rgba(0,0,0,.85),0 0 2px #000}
.cap span{display:inline-block;margin:0 .24em;opacity:.5}
.capin{background:rgba(8,9,13,.58);border-radius:22px;padding:6px 22px 10px}   /* 2026-12-17: readable on light shots too */
.cap span.key{color:#E8C268}
#brand .logo{position:absolute;left:44px;top:34px;display:flex;align-items:center;gap:12px;font:900 30px Poppins;color:#F4F1EA;
 letter-spacing:.06em;opacity:.92}
#brand .logo i{width:40px;height:40px;border-radius:50%;background:linear-gradient(#FFE7A3,#B07D1C);color:#0E1A4A;
 display:grid;place-items:center;font:900 24px Poppins;font-style:normal}
#brand .chap{position:absolute;right:44px;top:38px;padding:8px 20px;border-radius:999px;background:rgba(17,20,26,.8);
 border:1px solid rgba(232,194,104,.45);color:#E8C268;font:600 24px Inter;opacity:0}
#brand .prog{position:absolute;left:0;bottom:0;height:5px;width:0;background:linear-gradient(90deg,#B07D1C,#FFE7A3)}
"""


def _is_dark(image: Path) -> bool:
    from PIL import Image, ImageStat

    with Image.open(image) as im:
        return ImageStat.Stat(im.convert("L").resize((64, 40))).mean[0] < 110


def _e(text: Any) -> str:
    return html.escape(str(text), quote=True)


IMPORTMAP = '<script type="importmap">{"imports":{"three":"./three/three.module.js"}}</script>'


LIVE_DIR = ASSETS.parent / "goli3d" / "live"
HERO_DIR = ASSETS / "hero"
# the words that call each hero model (owner 2026-11-26: a lock only when the line is about locking, never for any
# "security"); matched on the object's own name first, then its label
HERO_WORDS = {
    "robot": ("robot", "humanoid", "android", "optimus", "droid"),
    "padlock": ("padlock", "lock", "locked", "unlock", "locks"),
    "shield": ("shield", "protect", "protection", "secure", "security", "safe", "antivirus", "firewall"),
    "cloud": ("cloud", "aws", "azure", "upload", "sync"),
    "database": ("database", "data base", "sql", "storage", "records", "postgres", "supabase", "db"),
    "brain": ("brain", "neural", "ai model", "llm", "intelligence", "reasoning", "mind"),
    "key": ("key", "api key", "password", "credential", "token", "access"),
    "globe": ("globe", "world", "worldwide", "global", "internet", "countries", "earth"),
}


# the colour of a thing (owner 2026-11-26: "make them colour match to a said thing"): a brand's own colour when the
# line names one, a colour word when it says one, else the house gold
THING_COLORS = {
    "tesla": "#E31937", "google": "#4285F4", "gemini": "#8E75FF", "microsoft": "#00A4EF", "copilot": "#00A4EF",
    "apple": "#A2AAAD", "meta": "#0866FF", "facebook": "#0866FF", "instagram": "#E1306C", "whatsapp": "#25D366",
    "nvidia": "#76B900", "claude": "#D97757", "anthropic": "#D97757", "openai": "#10A37F", "chatgpt": "#10A37F",
    "aws": "#FF9900", "amazon": "#FF9900", "netflix": "#E50914", "youtube": "#FF0000", "adobe": "#FA0F00",
    "supabase": "#3ECF8E", "github": "#8250DF", "spotify": "#1DB954", "shopify": "#95BF47", "stripe": "#635BFF",
    "figma": "#A259FF", "discord": "#5865F2", "slack": "#E01E5A", "python": "#3776AB", "samsung": "#1428A0",
    "intel": "#0071C5", "amd": "#ED1C24", "bitcoin": "#F7931A", "ethereum": "#627EEA", "zoom": "#2D8CFF",
    "canva": "#00C4CC", "perplexity": "#20808D", "linkedin": "#0A66C2", "tiktok": "#FE2C55", "cloudflare": "#F38020",
    "vercel": "#F4F1EA", "x": "#F4F1EA", "twitter": "#1D9BF0", "spacex": "#F4F1EA", "starlink": "#F4F1EA",
    "red": "#E53935", "blue": "#2450E6", "green": "#34C759", "yellow": "#F7C948", "orange": "#FF8A00",
    "purple": "#9B5CFF", "pink": "#FF4F9A", "black": "#2A2D33", "white": "#F4F1EA", "gold": "#E8C268", "silver": "#C0C6CE",
}


PALETTE = ("#4C7DFF", "#41E6A1", "#FF7890", "#38BDF8", "#B388FF", "#FFB547", "#2DD4BF")


def thing_color(*texts: str) -> str:
    for text in texts:
        low = str(text or "").lower()
        for name, color in THING_COLORS.items():
            if re.search(rf"\b{re.escape(name)}\b", low):
                return color
    return "#E8C268"


CC0_LIB = Path(os.environ.get("GOLIDE_CC0_LIB", str(Path.home() / ".cache" / "golide-cc0")))
GLASS_DEVICES = ("laptop", "phone", "server", "chip", "battery")
_CC0_INDEX: list | None = None


def hero_for(data: dict) -> str:
    """The hero model for a 3D object scene, by the object's name (then its label), or '' for the glass objects."""
    if not HERO_DIR.exists():
        return ""
    obj = data.get("object")
    name = (obj if isinstance(obj, str) else (obj or {}).get("name", "") if isinstance(obj, dict) else "") or ""
    for text in (str(name).lower(), str(data.get("label") or "").lower()):
        for hero, words in HERO_WORDS.items():
            if (HERO_DIR / f"{hero}.glb").exists() and any(re.search(rf"\b{re.escape(w)}\b", text) for w in words):
                return hero
    return ""


# 2026-11-27 (root cause of the frozen filming): when the filming starts a span at second T, HyperFrames' runtime
# replays the timeline's events up to T inside ONE seek, so every 3D layer's onUpdate fired hundreds of times and each
# drew a full 1080p frame in software WebGL (210 draws of the standing Goli before frame 1 at T=160; later spans more,
# until the watchdog gave up). A 3D draw now only records its latest time and draws ONCE, after the seek settles
# (a microtask, before the frame is captured): reproduced locally and fixed (17 draws, the span films).
G3D_LATER = ("<script>window.__g3dLater=function(k,fn){var P=window.__g3dPend||(window.__g3dPend={});var first=!(k in P);"
             "P[k]=fn;if(first)Promise.resolve().then(function(){var g=P[k];delete P[k];if(g)g();});};</script>")


def live_ready() -> bool:
    """The living studio can play: the rigged Goli and the 3D room are built (tools/goli3d_rig.py, goli3d_studio_live.py)."""
    return all((LIVE_DIR / f).exists() for f in ("goli.glb", "goli-rig.json", "studio.glb", "studio-set.json"))


def reactions(edit: dict[str, Any]) -> list[tuple[float, str]]:
    """When Goli reacts (owner 2026-11-13, point 4): the end of a spoken question or exclamation (from the
    captions' words), and the moment something lands on screen (a number, a metaphor, a 3D move)."""
    out: list[tuple[float, str]] = []
    for c in edit.get("captions") or []:
        for w in c.get("words") or []:
            text = str(w.get("text", "")).rstrip()
            if text.endswith("?"):
                out.append((float(w.get("at", c.get("start", 0))), "question"))
            elif text.endswith("!"):
                out.append((float(w.get("at", c.get("start", 0))), "exclaim"))
    for sc in edit.get("scenes") or []:
        d = sc.get("data") or {}
        if sc["type"] in ("metaphor", "object3d"):
            out.append((float(sc["start"]) + float(d.get("at", 1.0)), "land"))
        elif sc["type"] == "stat_counter":
            out.append((float(sc["start"]) + 1.25, "land"))
    return sorted(out)


def _shift(tween: str, t0: float) -> str:
    """A GSAP call whose last argument is its time from the scene start, moved to the scene's place in the video."""
    import re as _re
    m = _re.search(r",(-?[\d.]+)\);$", tween)
    return tween if not m else tween[:m.start()] + f",{t0 + float(m.group(1)):.3f});"


SHORT_CAP_CHARS = 30      # two lines at most at 60 px inside the phone's crop


def short_lines(caps: list[dict]) -> list[dict]:
    """owner 2026-11-25 ("captions collided with Goli"): a Short's caption band is two lines high, Goli stands under it.
    A longer line is cut at its words into lines that follow each other on the spoken timings."""
    out = []
    for c in caps:
        words = c.get("words") or []
        if len(" ".join(w["text"] for w in words)) <= SHORT_CAP_CHARS:
            out.append(c)
            continue
        keys, chunk, first = set(c.get("keys", [])), [], 0
        pieces = []
        for j, w in enumerate(words):
            if chunk and len(" ".join(x["text"] for x in chunk + [w])) > SHORT_CAP_CHARS:
                pieces.append((first, chunk))
                chunk, first = [], j
            chunk.append(w)
        pieces.append((first, chunk))
        for k, (first, chunk) in enumerate(pieces):
            start = float(c["start"]) if k == 0 else float(chunk[0]["at"])
            end = float(pieces[k + 1][1][0]["at"]) - 0.01 if k + 1 < len(pieces) else float(c["end"])
            out.append(dict(c, start=start, end=max(end, start + 0.2), words=chunk,
                            keys=[j - first for j in keys if first <= j < first + len(chunk)]))
    return out


class Composer:
    """Collects scene markup and one GSAP timeline."""

    def __init__(self, fmt: str = "long", outfit: str = "royal"):
        # a Short splits the frame: the proof on top (centred here), Goli at his desk below (LOWER_TOP down)
        self.cy = SIZES[fmt][1] // 2 if fmt == "long" else 580
        self.outfit = outfit
        self.zone = False        # this scene leaves the right quarter to Goli (long videos)
        self._subscribe_sid = None
        self.outfits: set[str] = set()
        # 2026-11-11 (owner): no two screenshots, photos or word cards may move the same way: each gets the
        # next entry, camera move, mark and pointer path from cycles of different lengths, so the
        # combination does not come round again for many shots
        self.n_shot = self.n_words = self.n_photo = 0
        self.fmt = fmt
        self.w, self.h = SIZES[fmt]
        self.parts: list[str] = []
        self.tweens: list[str] = []
        self.files: dict[str, Path] = {}
        self.sfx: list[dict[str, Any]] = []
        self.n = 0

    # ---- helpers
    def _id(self, kind: str) -> str:
        self.n += 1
        return f"s{self.n}-{kind}"

    def asset(self, path: Path) -> str:
        name = f"media/{len(self.files):02d}-{Path(path).name}"
        self.files[name] = Path(path)
        return name

    def tw(self, js: str) -> None:
        self.tweens.append(js)

    def cue(self, kind: str, t: float) -> None:
        self.sfx.append({"kind": kind, "t": round(t, 3)})

    def entrance(self, sid: str, t0: float, how: str) -> None:
        """How a scene comes in, chosen by the story beat (house skill: no dissolves)."""
        sel = f"#{sid} .stage"
        if how == "whip":
            self.tw(f'tl.fromTo("{sel}",{{x:{self.w * 0.9:.0f},filter:"blur(14px)"}},'
                    f'{{x:0,filter:"blur(0px)",duration:.32,ease:"power3.out"}},{t0:.3f});')
            self.cue("whoosh", t0 - 0.05)
        elif how == "wipe":
            self.tw(f'tl.fromTo("{sel}",{{clipPath:"inset(0 100% 0 0)"}},'
                    f'{{clipPath:"inset(0 0% 0 0)",duration:.45,ease:"power2.inOut"}},{t0:.3f});')
            self.cue("whoosh", t0)
        elif how == "dive":
            # owner 2026-12-16: a shot comes out of Goli's TV: from small at the screen's place to the full frame
            self.tw(f'tl.fromTo("{sel}",{{scale:.32,y:{-self.h * 0.12:.0f},opacity:.7}},'
                    f'{{scale:1,y:0,opacity:1,duration:.55,ease:"power3.inOut"}},{t0:.3f});')
            self.cue("whoosh", t0)
        elif how == "rise":
            # owner 2026-12-08 (half-second black frames between blocks): a scene comes in already visible, from
            # 0.45 opacity, so the cut never shows an empty stage
            self.tw(f'tl.fromTo("{sel}",{{y:90,scale:.94,opacity:.45}},'
                    f'{{y:0,scale:1,opacity:1,duration:.6,ease:"back.out(1.4)"}},{t0:.3f});')
        elif how == "push":
            # 2026-11-13 (owner, point 6): the same thought goes on: the last shot slides away as this one pushes in
            # 2026-11-13 (owner: "smooth"): a short glide with a fade, never a slam against the frame edge
            self.tw(f'tl.fromTo("{sel}",{{x:{self.w * 0.12:.0f},opacity:.5,filter:"blur(4px)"}},'
                    f'{{x:0,opacity:1,filter:"blur(0px)",duration:.45,ease:"power2.out"}},{t0:.3f});')
            self._exit(t0, f'{{x:{-self.w * 0.10:.0f},opacity:.6,filter:"blur(4px)",duration:.3,ease:"power1.in"}}')
            self.cue("whoosh", t0 - 0.1)
        elif how == "zoom":
            # going deeper into the same thing: the camera flies into the last shot and lands in this one
            self.tw(f'tl.fromTo("{sel}",{{scale:.72,filter:"blur(10px)"}},'
                    f'{{scale:1,filter:"blur(0px)",duration:.45,ease:"power3.out"}},{t0:.3f});')
            self._exit(t0, '{scale:1.55,filter:"blur(12px)",duration:.3,ease:"power2.in"}')
            self.cue("whoosh", t0 - 0.1)
        elif how == "iris":
            # the answer is revealed: a circle opens from the middle
            self.tw(f'tl.fromTo("{sel}",{{clipPath:"circle(0% at 50% 50%)"}},'
                    f'{{clipPath:"circle(80% at 50% 50%)",duration:.55,ease:"power2.inOut"}},{t0:.3f});')
            self.cue("riser", t0 - 0.6)
        elif how == "flash":
            # a big number lands: a gold flash and a punch
            fid = f"{sid}-flash"
            self.parts.append(f'<div id="{fid}" class="clip" data-start="{t0:.3f}" data-duration="0.5" '
                              f'style="position:absolute;inset:0;background:radial-gradient(circle,rgba(232,194,104,.55),'
                              f'rgba(232,194,104,0) 70%);z-index:30;pointer-events:none;opacity:0"></div>')
            self.tw(f'tl.fromTo("#{fid}",{{opacity:.9}},{{opacity:0,duration:.35,ease:"power2.out"}},{t0:.3f});')
            self.tw(f'tl.fromTo("{sel}",{{scale:1.08}},{{scale:1,duration:.35,ease:"power3.out"}},{t0:.3f});')
            self.cue("impact", t0)
        # "cut" and "match" (the same page goes on): nothing, the clip simply starts

    def _exit(self, t0: float, to: str) -> None:
        """The previous shot leaves in step with this one coming in (it ends exactly when this one starts)."""
        prev = getattr(self, "_prev_scene", None)
        if prev and abs(prev[1] - t0) < 0.05:
            self.tw(f'tl.to("#{prev[0]} .stage",{to},{t0 - 0.3:.3f});')

    def drift(self, sid: str, t0: float, dur: float, amount: float = 0.02) -> None:
        """Never a static frame: a slow push-in through the shot."""
        self.tw(f'tl.fromTo("#{sid} .cam",{{scale:1}},{{scale:{1 + amount * dur:.3f},duration:{dur:.3f},'
                f'ease:"none"}},{t0:.3f});')

    def scene(self, sid: str, t0: float, dur: float, inner: str) -> None:
        if "-host" not in sid:
            self._prev_scene, self._cur_scene = getattr(self, "_cur_scene", None), (sid, t0 + dur)
        if self.zone and self.fmt == "long":
            # 2026-11-12 (owner): Goli is in (nearly) every scene: the content keeps to the left three quarters
            # and Goli has the right quarter, so he is never pushed out and never covers the proof
            inner = (f'<div class="zone" style="position:absolute;inset:0;transform:scale({0.84 * getattr(self, "_boost", 1.0):.3f});'
                     f'transform-origin:2% 50%">{inner}</div>')
        elif self.zone and self.fmt == "short":
            # owner 2026-11-25: a Short is framed like the long video: the proof keeps to the top, above the captions,
            # and Goli stands under it (the long video's right quarter becomes the Short's bottom third)
            # owner 2026-11-25 (first Short with it): not pushed up to the top, where the phone hides it: the proof
            # sits between the phone's top crop (230 px) and the captions (1062 px), inside its side crops
            inner = (f'<div class="zone" style="position:absolute;inset:0;transform:translateY(120px) '
                     f'scale({0.84 * getattr(self, "_boost", 1.0):.3f});transform-origin:50% 0">{inner}</div>')
        elif abs(getattr(self, "_boost", 1.0) - 1.0) > 0.005:
            # 2026-11-13 (point 5): a scene measured too small is enlarged around its middle
            inner = (f'<div style="position:absolute;inset:0;transform:scale({self._boost:.3f});transform-origin:50% 50%">'
                     f'{inner}</div>')
        # the slow push-in grows from the content's side, so text on the left never drifts off the frame
        cam = ' style="transform-origin:22% 50%"' if self.zone and self.fmt == "long" else ""
        self.parts.append(f'<section id="{sid}" class="scene clip" data-start="{t0:.3f}" data-duration="{dur:.3f}">'
                          f'<div class="stage"><div class="cam"{cam}>{inner}</div></div></section>')

    # ---- templates
    def browser_shot(self, t0, dur, data, how="rise"):
        """A real source page as a floating card (never full screen): it grows in, the camera zooms
        inside the card to the fact, the highlighter draws over the exact words, a callout names the
        fact beside the card and a source tag sits under it. edge: "glass" (clean cut, gold rim,
        browser bar) or "fade" (no bar, edges melt into the background)."""
        sid = self._id("page")
        n = self.n_shot
        self.n_shot += 1
        entry, camera, mark, pointer = n % 5, (n * 2 + 1) % 4, (n * 3 + 2) % 4, (n + 1) % 3
        # on the light stage a page is a clean framed card with a soft shadow (melting edges and black glow are for the dark set)
        edge = "glass" if getattr(self, "light", False) else data.get("edge", "glass")
        spots = [dict(sp) for sp in (data.get("highlights") or [])[:2]]
        if not spots and data.get("headline"):
            # 2026-11-11 (owner): no screenshot without a zoom and a mark: the headline is the fact
            spots = [{"rect": data["headline"], "at": 0.9, "sweep": True}]
        callout = next((sp for sp in spots if sp.get("label")), None)
        zoomed = bool(data.get("zoomed"))           # the second, closer beat of the same page
        if zoomed:
            for sp in spots:
                sp["at"] = min(float(sp.get("at", 0.5)), 0.45)
        bar = 44 if edge == "glass" else 0
        if self.fmt == "long":
            fw = 1180 if callout else (1320, 1240, 1380)[n % 3]
            fx = 130 if callout else ((self.w - fw) // 2, 110, self.w - fw - 110)[n % 3]
        else:
            fw, fx = 940, 70                          # inside the Short's safe margins
        page_w = float(data.get("page_width", 1440))
        k = fw / page_w                                   # css px of the page -> card px
        with Image.open(data["image"]) as im:
            img_h = fw * im.height / im.width
        ph = min(img_h, fw * 0.6)                         # visible page height inside the card
        fh = ph + bar
        fy = (self.h - fh) / 2 - 20 if self.fmt == "long" else 150
        img = self.asset(data["image"])
        marks, hl_tweens = "", []
        dark = _is_dark(Path(data["image"]))
        for j, spot in enumerate(spots):
            x, y, w, h = spot["rect"]
            hx, hy, hw, hh = x * k - 6, y * k - 4, w * k + 12, h * k + 8
            style = (mark + j) % 4
            if style == 0 and (dark or spot.get("sweep")):
                style = 1                      # a highlighter vanishes on dark pages and long headlines
            at = t0 + float(spot.get("at", 1.2 + j * 1.0))
            if style == 0:                     # highlighter pen across the words
                marks += (f'<div class="hl" id="{sid}-hl{j}" style="left:{hx:.0f}px;top:{hy:.0f}px;'
                          f'width:0px;height:{hh:.0f}px"></div>')
                hl_tweens.append(f'tl.to("#{sid}-hl{j}",{{width:{hw:.0f},duration:.35,ease:"none"}},{at:.3f});')
            elif style == 1:                   # a gold box drawn round the words
                marks += (f'<div id="{sid}-hl{j}" style="position:absolute;left:{hx - 6:.0f}px;top:{hy - 6:.0f}px;'
                          f'width:{hw + 12:.0f}px;height:{hh + 12:.0f}px;border:4px solid #E8C268;border-radius:10px;'
                          f'box-shadow:0 0 18px rgba(232,194,104,.6)"></div>')
                hl_tweens.append(f'tl.fromTo("#{sid}-hl{j}",{{clipPath:"inset(0 100% 100% 0)"}},{{clipPath:"inset(0 0% 0% 0)",'
                                 f'duration:.4,ease:"power2.inOut"}},{at:.3f});')
            elif style == 2:                   # underline sweep
                marks += (f'<div class="hl dark" id="{sid}-hl{j}" style="left:{hx:.0f}px;top:{hy + hh * 0.86:.0f}px;'
                          f'width:0px;height:{max(5, hh * 0.1):.0f}px"></div>')
                hl_tweens.append(f'tl.to("#{sid}-hl{j}",{{width:{hw:.0f},duration:.32,ease:"power1.out"}},{at:.3f});')
            else:                              # a hand-drawn ellipse round it
                marks += (f'<div id="{sid}-hl{j}" style="position:absolute;left:{hx - 24:.0f}px;top:{hy - 18:.0f}px;'
                          f'width:{hw + 48:.0f}px;height:{hh + 36:.0f}px;border:4px solid #E8C268;border-radius:50%;'
                          f'transform-origin:50% 50%"></div>')
                hl_tweens.append(f'tl.fromTo("#{sid}-hl{j}",{{scale:1.5,rotation:-8,opacity:0}},{{scale:1,rotation:-2,opacity:1,'
                                 f'duration:.38,ease:"back.out(2)"}},{at:.3f});')
            self.cue("click", at)
            if j == 0:      # a pointer glides in and clicks on the fact
                px, py = hx + min(hw, 220) * 0.5, hy + hh * 0.75
                marks += (f'<div id="{sid}-cur" style="position:absolute;left:{px:.0f}px;top:{py:.0f}px;width:46px;height:46px;'
                          f'opacity:0;z-index:5"><svg viewBox="0 0 24 24" width="46" height="46"><path d="M4 2 L4 19 L8.5 15 '
                          f'L11.5 22 L14.5 20.6 L11.6 13.8 L18 13.8 Z" fill="#fff" stroke="#111" stroke-width="1.6" '
                          f'stroke-linejoin="round"/></svg></div><div id="{sid}-rip" style="position:absolute;left:{px - 30:.0f}px;'
                          f'top:{py - 30:.0f}px;width:60px;height:60px;border-radius:50%;border:4px solid #E8C268;opacity:0"></div>')
                fromx, fromy = ((160, 120), (-220, 40), (40, -180))[pointer]
                hl_tweens.append(f'tl.fromTo("#{sid}-cur",{{x:{fromx},y:{fromy},opacity:0}},{{x:0,y:0,opacity:1,duration:.45,'
                                 f'ease:"{("power2.out", "power3.inOut", "back.out(1.2)")[pointer]}"}},{max(t0 + 0.05, at - 0.5):.3f});')
                hl_tweens.append(f'tl.fromTo("#{sid}-cur",{{scale:1}},{{scale:.8,duration:.08,yoyo:true,repeat:1,'
                                 f'immediateRender:false}},{at - 0.05:.3f});')
                hl_tweens.append(f'tl.fromTo("#{sid}-rip",{{scale:.3,opacity:1}},{{scale:1.8,opacity:0,duration:.45,'
                                 f'ease:"power2.out"}},{at - 0.02:.3f});')
            if spot.get("ring"):
                r = max(hw, hh) * 0.85
                marks += (f'<div class="ring" id="{sid}-ring{j}" style="left:{hx + hw / 2 - r:.0f}px;'
                          f'top:{hy + hh / 2 - r:.0f}px;width:{2 * r:.0f}px;height:{2 * r:.0f}px"></div>')
                hl_tweens.append(f'tl.fromTo("#{sid}-ring{j}",{{scale:1.6,opacity:0}},{{scale:1,opacity:1,'
                                 f'duration:.4,ease:"back.out(2)"}},{at + 0.3:.3f});')
        chrome = ""
        if bar:
            chrome = (f'<div class="bar"><div class="dot" style="background:#ff5f57"></div><div class="dot" '
                      f'style="background:#febc2e"></div><div class="dot" style="background:#28c840"></div>'
                      f'<div class="url">{_e(data.get("url", ""))}</div></div>')
        look = ("border:1.5px solid rgba(232,194,104,.55);box-shadow:0 0 0 1px rgba(0,0,0,.4),0 30px 90px rgba(0,0,0,.7),"
                "0 0 60px rgba(232,194,104,.18)" if edge == "glass" else
                "border-radius:28px;-webkit-mask-image:radial-gradient(ellipse 72% 70% at 50% 50%,#000 58%,transparent 100%);"
                "mask-image:radial-gradient(ellipse 72% 70% at 50% 50%,#000 58%,transparent 100%);box-shadow:none")
        tag = ""
        if getattr(self, "light", False):
            look = "border:1.5px solid rgba(13,19,36,.12);box-shadow:0 34px 80px -20px rgba(12,26,58,.42),0 10px 26px -10px rgba(12,26,58,.22)"
            tag = "in the bar"
        domain = re.sub(r"^https?://(www\.)?", "", str(data.get("url", ""))).split("/")[0]
        if tag:
            domain = ""             # its address bar already names the source; the tag under it touched the captions
        inner = (f'<div class="frame" id="{sid}-f" style="left:{fx}px;top:{fy:.0f}px;width:{fw}px;height:{fh:.0f}px;{look}">'
                 f'{chrome}<div class="page" style="top:{bar}px"><div id="{sid}-pg" style="position:absolute;left:0;top:0;'
                 f'width:{fw}px;height:{img_h:.0f}px"><img src="{img}">{marks}</div></div></div>')
        if domain and not data.get("no_tag"):
            inner += (f'<div class="chip" id="{sid}-src" style="position:absolute;left:{fx}px;top:{fy + fh + 26:.0f}px;'
                      f'font-size:24px">Source · {_e(domain)}</div>')
        if callout and self.fmt == "short":     # one compact band that ends above the captions
            top = min(fy + fh + 84, 1062 - 150)
            inner += (f'<div class="card" id="{sid}-co" style="position:absolute;left:{fx}px;top:{top:.0f}px;'
                      f'width:{fw}px;box-sizing:border-box;padding:20px 30px;border-color:rgba(232,194,104,.5);'
                      f'display:flex;align-items:baseline;gap:22px;white-space:nowrap;overflow:hidden">'
                      f'<div style="font:900 64px/1 Poppins;color:#E8C268">{_e(callout["label"])}</div>'
                      f'<div class="label" style="font-size:30px;overflow:hidden;text-overflow:ellipsis">{_e(callout.get("sub", ""))}</div></div>')
        elif callout:
            cx0 = fx + fw + 60
            cw = self.w - cx0 - 70
            # 2026-11-12 (owner: a cut-off card): the label never runs past its card: sized to its longest word
            longest = max((len(x) for x in str(callout["label"]).split()), default=1)
            fs = int(max(40, min(84, (cw - 64) / (0.66 * longest))))
            inner += (f'<div class="card" id="{sid}-co" style="position:absolute;left:{cx0}px;top:{self.h * .24:.0f}px;'
                      f'width:{cw}px;box-sizing:border-box;padding:30px 32px;border-color:rgba(232,194,104,.5);overflow:hidden">'
                      f'<div style="font:900 {fs}px/1.05 Poppins;color:#E8C268;overflow-wrap:anywhere">{_e(callout["label"])}</div>'
                      f'<div class="label" style="margin-top:14px;font-size:30px">{_e(callout.get("sub", ""))}</div></div>')
        self.scene(sid, t0, dur, inner)
        if zoomed:      # a hard cut to the closer shot
            self.cue("click", t0)
        else:           # never slams in full screen; five different ways in
            start, ease = (('{scale:.62,y:70,opacity:0}', "back.out(1.3)"),
                           (f'{{x:{-self.w * .55:.0f},rotationY:32,transformPerspective:1400,opacity:0}}', "power3.out"),
                           ('{y:-320,rotation:-4,opacity:0}', "back.out(1.1)"),
                           ('{rotationX:-62,y:90,transformPerspective:1400,transformOrigin:"50% 100%",opacity:0}', "power3.out"),
                           ('{scale:1.35,opacity:0,filter:"blur(12px)"}', "power2.out"))[entry]
            end = '{scale:1,x:0,y:0,rotation:0,rotationX:0,rotationY:0,opacity:1,filter:"blur(0px)"'
            self.tw(f'tl.fromTo("#{sid}-f",{start},{end},duration:.6,ease:"{ease}"}},{t0:.3f});')
            self.cue("whoosh", t0)
        if domain and not data.get("no_tag"):
            self.tw(f'tl.fromTo("#{sid}-src",{{y:20,opacity:0}},{{y:0,opacity:1,duration:.4,ease:"power3.out"}},{t0 + 0.5:.3f});')
        if spots:   # camera zooms INSIDE the card to the facts, page edges never show
            x0 = min(sp["rect"][0] for sp in spots) * k; y0 = min(sp["rect"][1] for sp in spots) * k
            x1 = max(sp["rect"][0] + sp["rect"][2] for sp in spots) * k
            y1 = max(sp["rect"][1] + sp["rect"][3] for sp in spots) * k
            ox, oy = (x0 + x1) / 2, (y0 + y1) / 2
            z = max(1.0, min(float(data.get("zoom", 1.9)), 0.75 * fw / max(1.0, x1 - x0)))
            dx = min(max((fw / 2 - ox), -(fw - ox) * (z - 1)), ox * (z - 1))
            dy = min(max((ph / 2 - oy), ph - oy - (img_h - oy) * z), oy * (z - 1))
            if zoomed:
                z2 = z * 1.08
                dx2 = min(max((fw / 2 - ox), -(fw - ox) * (z2 - 1)), ox * (z2 - 1))
                dy2 = min(max((ph / 2 - oy), ph - oy - (img_h - oy) * z2), oy * (z2 - 1))
                if n % 2:
                    self.tw(f'tl.fromTo("#{sid}-pg",{{x:{dx - fw * .08:.0f},y:{dy:.0f},scale:{z:.3f},transformOrigin:"{ox:.0f}px {oy:.0f}px"}},'
                            f'{{x:{dx + fw * .08:.0f},duration:{dur:.2f},ease:"none"}},{t0:.3f});')
                else:
                    self.tw(f'tl.fromTo("#{sid}-pg",{{x:{dx:.0f},y:{dy:.0f},scale:{z:.3f},transformOrigin:"{ox:.0f}px {oy:.0f}px"}},'
                            f'{{x:{dx2:.0f},y:{dy2:.0f},scale:{z2:.3f},duration:{dur:.2f},ease:"none"}},{t0:.3f});')
            else:
                at = max(t0 + 0.45, t0 + float(spots[0].get("at", 1.2)) - 0.5)
                origin = f'transformOrigin:"{ox:.0f}px {oy:.0f}px"'
                if data.get("record") and dur >= 2.5:
                    # 2026-11-12 (owner): like a screen recording: the page is scrolled with the mouse wheel in a
                    # few human steps from the top down to the fact, then the camera leans in on it
                    target = max(ph - img_h, min(0.0, ph * .42 - oy))
                    steps = 3 if target < -ph * .6 else 2
                    span = max(0.9, min(at - t0 - 0.2, dur * .55))
                    for k in range(steps):
                        when = t0 + 0.3 + span * k / steps
                        y_k = target * (k + 1) / steps
                        self.tw(f'tl.to("#{sid}-pg",{{y:{y_k:.0f},duration:{span / steps * .55:.2f},ease:"power2.out"}},{when:.3f});')
                        self.cue("click", when) if k == 0 else None
                    lean = t0 + 0.3 + span + 0.1
                    zf = max(z, 1.35)
                    # scaled around the fact: the fact sits a little above the middle, page edges never show
                    yl = min(max(ph * .45 - oy, ph - oy - (img_h - oy) * zf), oy * (zf - 1))
                    xl = min(max(fw / 2 - ox, -(fw - ox) * (zf - 1)), ox * (zf - 1))
                    self.tw(f'tl.to("#{sid}-pg",{{x:{xl:.0f},y:{yl:.0f},scale:{zf:.3f},'
                            f'{origin},duration:.7,ease:"power2.inOut"}},{lean:.3f});')
                elif camera == 0:                # straight push to the fact
                    self.tw(f'tl.to("#{sid}-pg",{{x:{dx:.0f},y:{dy:.0f},scale:{z:.3f},{origin},duration:.8,'
                            f'ease:"power2.inOut"}},{at:.3f});')
                elif camera == 1:              # scroll down the page, then lean in
                    zs = 1 + (z - 1) * 0.55
                    dys = min(max((ph / 2 - oy), ph - oy - (img_h - oy) * zs), oy * (zs - 1))
                    self.tw(f'tl.to("#{sid}-pg",{{y:{dys:.0f},scale:{zs:.3f},{origin},duration:1.0,ease:"power1.inOut"}},'
                            f'{max(t0 + 0.2, at - 0.6):.3f});')
                    self.tw(f'tl.to("#{sid}-pg",{{x:{dx:.0f},y:{dy:.0f},scale:{z:.3f},duration:.5,ease:"power2.out"}},'
                            f'{at + 0.45:.3f});')
                elif camera == 2:              # already close, sliding across to the fact
                    self.tw(f'tl.fromTo("#{sid}-pg",{{x:{dx + fw * .3:.0f},y:{dy:.0f},scale:{z:.3f},{origin}}},'
                            f'{{x:{dx:.0f},duration:{max(0.9, at - t0 + 0.2):.2f},ease:"power2.out"}},{t0:.3f});')
                else:                          # overshoot past the fact and settle back
                    self.tw(f'tl.to("#{sid}-pg",{{x:{dx:.0f},y:{dy:.0f},scale:{z * 1.12:.3f},{origin},duration:.55,'
                            f'ease:"power3.in"}},{at:.3f});')
                    self.tw(f'tl.to("#{sid}-pg",{{scale:{z:.3f},duration:.45,ease:"back.out(1.6)"}},{at + 0.55:.3f});')
        if callout:
            at = t0 + float(callout.get("at", 1.2)) + 0.35
            self.tw(f'tl.fromTo("#{sid}-co",{{x:60,opacity:0}},{{x:0,opacity:1,duration:.55,ease:"back.out(1.5)"}},{at:.3f});')
            self.cue("pop", at)
        if self.fmt == "long":
            self.drift(sid, t0, dur, 0.006)
        for js in hl_tweens:
            self.tw(js)

    def photo(self, t0, dur, data, how="rise"):
        """The source's own picture as a block: framed, slow Ken Burns push, source tag."""
        sid = self._id("photo")
        with Image.open(data["image"]) as im:
            ratio = im.height / im.width
        fw = 940 if self.fmt == "short" else 1300
        if ratio > .8:                         # a portrait or a square is shown whole, never as a band cut from its middle
            fw = min(fw, round(760 / ratio))
        fh = min(fw * ratio, 760 if self.fmt == "short" else 760)
        fx, fy = (self.w - fw) / 2, (self.cy - fh / 2 - 20)
        if self.zone and self.fmt == "long":     # Goli beside it: the card keeps to the left, clear of his arm
            fx = 90 if fw > 1000 else 90 + (1210 - fw) // 2
        img = self.asset(data["image"])
        domain = re.sub(r"^https?://(www\.)?", "", str(data.get("url", ""))).split("/")[0]
        inner = (f'<div class="frame" id="{sid}-f" style="left:{fx:.0f}px;top:{fy:.0f}px;width:{fw}px;height:{fh:.0f}px;'
                 f'border:2px solid #F2C14E;box-shadow:0 30px 90px rgba(0,0,0,.7),0 0 10px rgba(242,193,78,.9),0 0 26px rgba(242,193,78,.45)">'
                 f'<img id="{sid}-i" src="{img}" style="position:absolute;left:0;top:50%;width:100%;transform-origin:50% 50%"></div>')
        if domain:
            inner += (f'<div class="chip" id="{sid}-src" style="position:absolute;left:{fx:.0f}px;top:{fy + fh + 24:.0f}px;'
                      f'font-size:24px">Source · {_e(domain)}</div>')
        self.scene(sid, t0, dur, inner)
        v = self.n_photo % 3
        self.n_photo += 1
        start = ('{scale:.7,rotation:-3,opacity:0}', '{x:-140,rotationY:25,transformPerspective:1400,opacity:0}',
                 '{clipPath:"inset(50% 0 50% 0)"}')[v]
        end = ('{scale:1,rotation:0,opacity:1', '{x:0,rotationY:0,opacity:1', '{clipPath:"inset(0% 0 0% 0)"')[v]
        self.tw(f'tl.fromTo("#{sid}-f",{start},{end},duration:.5,ease:"power3.out"}},{t0:.3f});')
        move = (('{yPercent:-50,scale:1.04,x:0}', f'{{yPercent:-50,scale:1.16,x:-20,duration:{dur:.2f},ease:"none"}}'),
                ('{yPercent:-50,scale:1.12,x:-50}', f'{{yPercent:-50,scale:1.12,x:50,duration:{dur:.2f},ease:"none"}}'),
                ('{yPercent:-50,scale:1.22,x:0}', f'{{yPercent:-50,scale:1.04,x:0,duration:{dur:.2f},ease:"power1.out"}}'))[v]
        self.tw(f'tl.fromTo("#{sid}-i",{move[0]},{move[1]},{t0:.3f});')
        self.cue("whoosh", t0)

    def stat_counter(self, t0, dur, data, how="whip"):
        """A real number counts up, punches and sits on a label (impact sound)."""
        sid = self._id("stat")
        value = float(data["value"])
        prefix, suffix = data.get("prefix", ""), data.get("suffix", "")
        decimals = int(data.get("decimals", 0))
        source = f'<div class="chip" style="margin-top:26px">{_e(data["source"])}</div>' if data.get("source") else ""
        cw = min(1100, self.w - 100)
        digits = len(f"{prefix}{value:,.{decimals}f}{suffix}")
        size = int(min(220, cw * 1.55 / max(1, digits)))
        inner = (f'<div class="card" style="position:absolute;left:50%;top:{self.cy}px;width:{cw}px;height:{760 if self.fmt == "short" else 560}px;'
                 f'margin:-{380 if self.fmt == "short" else 280}px 0 0 -{cw // 2}px;display:flex;flex-direction:column;align-items:center;justify-content:center;'
                 f'text-align:center;box-sizing:border-box;padding:0 40px">'
                 f'<div class="num" style="font-size:{size}px"><span>{_e(prefix)}</span><span id="{sid}-n">0</span><span>{_e(suffix)}</span></div>'
                 f'<div class="label" id="{sid}-l" style="margin-top:22px">{_e(data.get("label", ""))}</div>'
                 f'{source}</div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        at = t0 + 0.35
        self.tw(f'(function(){{const o={{v:0}};const el=document.getElementById("{sid}-n");'
                f'tl.to(o,{{v:{value},duration:.9,ease:"power2.out",onUpdate:()=>{{el.textContent='
                f'o.v.toLocaleString("en-US",{{minimumFractionDigits:{decimals},maximumFractionDigits:{decimals}}})}}}},{at:.3f});}})();')
        self.tw(f'tl.fromTo("#{sid} .num",{{scale:1}},{{scale:1.08,duration:.12,yoyo:true,repeat:1,ease:"power2.out"}},{at + 0.9:.3f});')
        self.tw(f'tl.fromTo("#{sid}-l",{{y:24,opacity:0}},{{y:0,opacity:1,duration:.5,ease:"power3.out"}},{at + 0.3:.3f});')
        self.cue("riser", at)                 # the count builds into the number, then it lands
        self.sfx.append({"kind": "count", "t": round(at, 3), "dur": 0.9})     # ReachMora: ticks while it counts
        self.cue("impact", at + 0.9)
        self.drift(sid, t0, dur, 0.012)

    def kinetic_title(self, t0, dur, data, how="cut"):
        """Words build on their spoken times; the punch word is marked. Four looks in turn (owner
        2026-11-11: no word card may look like the one before it)."""
        sid = self._id("title")
        v = self.n_words % 4
        self.n_words += 1
        from .editor import _no_dots
        words = [dict(w, text=_no_dots(w["text"])) for w in data["words"]]    # [{"text":..,"at":..}], no "..." shown
        # 2026-11-13 (review): never an empty frame while waiting for the first spoken word: the line starts
        # building within a quarter second of the cut, keeping its own rhythm after that
        late = min((float(w.get("at", 0)) for w in words), default=0.0) - 0.25
        if late > 0:
            words = [dict(w, at=float(w.get("at", 0)) - late) for w in words]
        punch = str(data.get("punch", "")).lower()
        sub = f'<div class="label" style="margin-top:28px">{_e(data["sub"])}</div>' if data.get("sub") else ""
        is_punch = [w["text"].lower().strip(".,!?") == punch for w in words]
        long = self.fmt == "long"
        m = 120 if long else 70
        size = (112 if long else 104, 120 if long else 112, 104 if long else 96, 132 if long else 124)[v]
        # 2026-11-13 (owner: words ran off the frame): the Short keeps inside the phone's crop (130 left, 160 right)
        # and the longest word always fits its line (Poppins 900 is about .66 em a letter, capitals .74)
        left_m, right_m = (m, m) if long else (130, 160)
        room = self.w - left_m - right_m - (46 if v == 2 else 0)
        longest = max((len(str(w["text"])) for w in (words[:4] if v == 3 else words)), default=1)
        per = 0.74 if v == 3 else 0.66
        size = int(min(size, room / max(1, longest * per)))
        if v == 1:      # centred, the punch word on a gold block
            spans = "".join(f'<span class="word" id="{sid}-w{i}" style="{"background:#E8C268;color:#0B0E16;padding:0 .18em;border-radius:12px" if p else ""}">'
                            f'{_e(w["text"])}</span>' for i, (w, p) in enumerate(zip(words, is_punch)))
            body = f'<div class="title" style="text-align:center;font-size:{size}px;line-height:1.12">{spans}</div>'
        elif v == 2:    # a gold rule on the left, words slide in from the right
            spans = "".join(f'<span class="word{" gold" if p else ""}" id="{sid}-w{i}">{_e(w["text"])}</span>'
                            for i, (w, p) in enumerate(zip(words, is_punch)))
            body = (f'<div style="display:flex;gap:34px;align-items:stretch"><div id="{sid}-rule" style="width:12px;'
                    f'border-radius:6px;background:#E8C268;transform-origin:50% 0"></div>'
                    f'<div class="title" style="text-align:left;font-size:{size}px">{spans}</div></div>')
        elif v == 3:    # one word per line, stacked big, the punch word outlined in gold
            spans = "".join(f'<div class="word" id="{sid}-w{i}" style="display:block;{"color:transparent;-webkit-text-stroke:3px #E8C268" if p else ""}">'
                            f'{_e(w["text"])}</div>' for i, (w, p) in enumerate(zip(words[:4], is_punch[:4])))
            words, is_punch = words[:4], is_punch[:4]
            body = f'<div class="title" style="text-align:center;font-size:{size}px;line-height:.98;text-transform:uppercase">{spans}</div>'
        else:           # left, rising, the punch word gold
            spans = "".join(f'<span class="word{" gold" if p else ""}" id="{sid}-w{i}">{_e(w["text"])}</span>'
                            for i, (w, p) in enumerate(zip(words, is_punch)))
            body = f'<div class="title" style="text-align:left;font-size:{size}px">{spans}</div>'
        inner = (f'<div style="position:absolute;left:{left_m}px;right:{right_m}px;top:{self.cy}px;transform:translateY(-50%)">'
                 f'{body}{sub}</div>')
        self.scene(sid, t0, dur, inner)
        if v == 2:
            self.tw(f'tl.fromTo("#{sid}-rule",{{scaleY:0}},{{scaleY:1,duration:.35,ease:"power3.out"}},{t0:.3f});')
        start = ('{y:60,opacity:0,clipPath:"inset(0 0 100% 0)"}', '{scale:1.6,opacity:0}', '{x:120,opacity:0}',
                 '{y:-40,opacity:0,rotationX:-70,transformPerspective:900}')[v]
        end = ('{y:0,opacity:1,clipPath:"inset(0 0 0% 0)",duration:.45,ease:"back.out(1.6)"}',
               '{scale:1,opacity:1,duration:.3,ease:"power3.out"}', '{x:0,opacity:1,duration:.35,ease:"power3.out"}',
               '{y:0,opacity:1,rotationX:0,duration:.4,ease:"back.out(1.4)"}')[v]
        for i, w in enumerate(words):
            at = t0 + float(w.get("at", i * 0.18))
            self.tw(f'tl.fromTo("#{sid}-w{i}",{start},{end},{at:.3f});')
            if is_punch[i]:
                self.tw(f'tl.fromTo("#{sid}-w{i}",{{scale:1}},{{scale:1.15,duration:.18,yoyo:true,repeat:1,'
                        f'ease:"power2.out",immediateRender:false}},{at + 0.45:.3f});')
                self.cue("impact", at + 0.45)
        self.drift(sid, t0, dur, (0.015, 0.0, 0.01, 0.02)[v])

    def chapter_card(self, t0, dur, data, how="whip"):
        sid = self._id("chapter")
        ink = "color:#0d1324;" if getattr(self, "light", False) else ""      # on the light stage of the written scenes
        m = 140 if self.fmt == "long" else 80
        inner = (f'<div style="position:absolute;left:{m}px;right:{m}px;top:{self.cy}px;transform:translateY(-50%)">'
                 f'<div class="chip" id="{sid}-c"{"" if data.get("number") else ' style="visibility:hidden"'}>{_e(data.get("number", ""))}</div>'
                 f'<div class="title" id="{sid}-t" style="{ink}margin-top:26px;font-size:{128 if self.fmt == "long" else 104}px">{_e(data["title"])}</div>'
                 f'<div id="{sid}-u" style="height:10px;width:0;background:{"#2f5bff" if ink else "#E8C268"};margin-top:26px;border-radius:5px"></div></div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        self.cue("riser", t0 - 1.2)
        self.tw(f'tl.fromTo("#{sid}-t",{{clipPath:"inset(0 100% 0 0)"}},{{clipPath:"inset(0 0% 0 0)",duration:.6,ease:"power2.inOut"}},{t0 + 0.2:.3f});')
        self.tw(f'tl.to("#{sid}-u",{{width:420,duration:.5,ease:"power3.out"}},{t0 + 0.6:.3f});')
        self.drift(sid, t0, dur, 0.02)
        # owner 2026-11-25: it leaves smoothly the moment the stage is named and the explaining starts
        self.tw(f'tl.to("#{sid}-t, #{sid}-u, #{sid}-c",{{y:-60,opacity:0,filter:"blur(6px)",duration:.28,ease:"power2.in",'
                f'stagger:.03}},{t0 + max(0.7, dur - 0.32):.3f});')

    def quote_card(self, t0, dur, data, how="rise"):
        sid = self._id("quote")
        words = str(data["text"]).split()
        mark = {w.lower().strip(".,") for w in data.get("mark", [])}
        body = " ".join(f'<span class="{"gold" if w.lower().strip(".,") in mark else ""}">{_e(w)}</span>' for w in words)
        cw = min(1300, self.w - 100)
        inner = (f'<div class="card" style="position:absolute;left:50%;top:{self.cy}px;width:{cw}px;margin-left:-{cw // 2}px;'
                 f'transform:translateY(-50%);padding:70px 70px;box-sizing:border-box">'
                 f'<div style="font:900 120px/0.6 Poppins;color:#E8C268">&ldquo;</div>'
                 f'<div style="font:800 {58 if self.fmt == "long" else 66}px/1.22 Poppins">{body}</div>'
                 f'<div class="label" style="margin-top:34px">{_e(data.get("who", ""))}</div></div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        self.drift(sid, t0, dur, 0.012)

    def comparison(self, t0, dur, data, how="wipe"):
        """Two sides; the rows build one by one; the winning value glows gold."""
        sid = self._id("compare")
        left, right = data["left"], data["right"]
        lw, vw = (420, 330) if self.fmt == "long" else (290, 320)
        big = self.fmt == "short"
        cw = lw + 2 * vw + 120
        rows = ""
        for i, (label, a, b) in enumerate(data["rows"]):
            win = data.get("winners", [None] * len(data["rows"]))[i]
            rows += (f'<div class="row" id="{sid}-r{i}" style="padding:{34 if big else 18}px 0;border-top:1px solid rgba(255,255,255,.08)">'
                     f'<div class="label" style="width:{lw}px;font-size:{40 if big else 34}px">{_e(label)}</div>'
                     f'<div style="width:{vw}px;font:800 {60 if big else 46}px Poppins;{"color:#E8C268" if win == "left" else ""}">{_e(a)}</div>'
                     f'<div style="width:{vw}px;font:800 {60 if big else 46}px Poppins;{"color:#E8C268" if win == "right" else ""}">{_e(b)}</div></div>')
        inner = (f'<div class="card" style="position:absolute;left:50%;top:{self.cy}px;width:{cw}px;margin-left:-{cw // 2}px;'
                 f'transform:translateY(-50%);padding:{70 if big else 50}px 60px;box-sizing:border-box">'
                 f'<div class="row" style="padding-bottom:14px"><div style="width:{lw}px"></div>'
                 f'<div style="width:{vw}px;font:900 {52 if big else 50}px Poppins">{_e(left)}</div>'
                 f'<div style="width:{vw}px;font:900 {52 if big else 50}px Poppins;color:#38BDF8">{_e(right)}</div></div>{rows}</div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        for i in range(len(data["rows"])):
            at = t0 + 0.5 + i * float(data.get("gap", 0.55))
            self.tw(f'tl.fromTo("#{sid}-r{i}",{{x:-40,opacity:0}},{{x:0,opacity:1,duration:.45,ease:"back.out(1.4)"}},{at:.3f});')
            self.cue("click", at)
        self.drift(sid, t0, dur, 0.01)

    def steps(self, t0, dur, data, how="wipe"):
        if data.get("image"):
            return self.steps_on_page(t0, dur, data, how)
        sid = self._id("steps")
        items = "".join(f'<div class="row" id="{sid}-i{i}" style="gap:28px;margin:22px 0">'
                        f'<div style="width:86px;height:86px;border-radius:24px;background:#E8C268;color:#07080B;'
                        f'display:grid;place-items:center;font:900 46px Poppins">{i + 1}</div>'
                        f'<div style="font:800 {68 if self.fmt == "short" else 54}px/1.1 Poppins">{_e(s)}</div></div>' for i, s in enumerate(data["items"]))
        m = 180 if self.fmt == "long" else 70
        inner = (f'<div style="position:absolute;left:{m}px;right:{m}px;top:{self.cy}px;transform:translateY(-50%)">'
                 f'<div class="label" style="margin-bottom:18px">{_e(data.get("heading", ""))}</div>{items}</div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        for i in range(len(data["items"])):
            at = t0 + float((data.get("at") or [0.3 + 0.7 * j for j in range(len(data["items"]))])[i])
            self.tw(f'tl.fromTo("#{sid}-i{i}",{{clipPath:"inset(0 100% 0 0)",x:-30}},{{clipPath:"inset(0 0% 0 0)",x:0,'
                    f'duration:.45,ease:"power2.out"}},{at:.3f});')
            self.cue("click", at)
        self.drift(sid, t0, dur, 0.012)

    def steps_on_page(self, t0, dur, data, how="rise"):
        """Owner 2026-11-25 ("steps to be shown without skipping, on screenshots"; Outskill's numbered cards): the
        product's real page in a browser frame, the camera drifting down it, and the numbered steps building beside
        it one by one on their spoken words: the step being said lit gold, the ones done ticked and dimmed."""
        sid = self._id("spg")
        long = self.fmt == "long"
        items = list(data["items"])[:4]
        ats = list(data.get("at") or [0.3 + 0.8 * j for j in range(len(items))])
        if long:
            fw, fx, top = 900, 70, 150
            ph = 700
            cx, cw = fx + fw + 50, 560
            cy = top + (ph + 44) / 2
        else:
            fw, fx, top = 900, 90, 190
            ph = 380
            cx, cw = 90, 900
            cy = top + ph + 44 + 40 + len(items) * 70
        with Image.open(data["image"]) as im:
            img_h = fw * im.height / im.width
        ph = min(ph, img_h)
        bar = 44
        img = self.asset(data["image"])
        chrome = (f'<div class="bar"><div class="dot" style="background:#ff5f57"></div><div class="dot" '
                  f'style="background:#febc2e"></div><div class="dot" style="background:#28c840"></div>'
                  f'<div class="url">{_e(data.get("url", ""))}</div></div>')
        fs = 40 if long else 38
        rows = ""
        for i, it in enumerate(items):
            rows += (f'<div id="{sid}-c{i}" style="display:flex;align-items:center;gap:22px;margin:0 0 {22 if long else 14}px;padding:{20 if long else 14}px 24px;'
                     f'border-radius:22px;background:rgba(14,15,22,.92);border:2px solid rgba(232,194,104,.25);opacity:0">'
                     f'<div style="position:relative;flex:none;width:{fs * 1.7:.0f}px;height:{fs * 1.7:.0f}px">'
                     f'<div id="{sid}-n{i}" style="position:absolute;inset:0;border-radius:50%;background:#E8C268;color:#07080B;'
                     f'display:grid;place-items:center;font:900 {fs}px Poppins">{i + 1}</div>'
                     f'<div id="{sid}-k{i}" style="position:absolute;inset:0;border-radius:50%;background:#2a2c35;color:#E8C268;'
                     f'display:grid;place-items:center;font:900 {fs}px Poppins;opacity:0">&#10003;</div></div>'
                     f'<div style="font:800 {fs}px/1.15 Poppins;color:#fff;overflow-wrap:anywhere">{_e(it)}</div></div>')
        head = (f'<div class="label" style="margin-bottom:22px;color:#E8C268">{_e(data.get("heading", ""))}</div>'
                if data.get("heading") else "")
        inner = (f'<div class="frame" id="{sid}-f" style="left:{fx}px;top:{top}px;width:{fw}px;height:{ph + bar:.0f}px;'
                 f'border:2px solid #F2C14E;box-shadow:0 30px 90px rgba(0,0,0,.7),0 0 10px rgba(242,193,78,.9),0 0 26px rgba(242,193,78,.45)">'
                 f'{chrome}<div class="page" style="top:{bar}px"><div id="{sid}-pg" style="position:absolute;left:0;top:0;'
                 f'width:{fw}px;height:{img_h:.0f}px"><img src="{img}" style="width:{fw}px"></div></div></div>'
                 f'<div id="{sid}-col" style="position:absolute;left:{cx}px;width:{cw}px;top:{cy:.0f}px;transform:translateY(-50%)">'
                 f'{head}{rows}</div>')
        self.scene(sid, t0, dur, inner)
        self.tw(f'tl.fromTo("#{sid}-f",{{x:-80,opacity:.4}},{{x:0,opacity:1,duration:.5,ease:"power3.out"}},{t0:.3f});')
        self.cue("whoosh", t0)
        travel = max(0.0, min(img_h - ph, ph * 0.6))
        if travel > 10:
            self.tw(f'tl.to("#{sid}-pg",{{y:{-travel:.0f},duration:{max(1.0, dur - 0.6):.2f},ease:"sine.inOut"}},{t0 + 0.4:.3f});')
        for i in range(len(items)):
            at = t0 + float(ats[i] if i < len(ats) else 0.3 + 0.8 * i)
            self.tw(f'tl.fromTo("#{sid}-c{i}",{{x:60,opacity:0}},{{x:0,opacity:1,duration:.4,ease:"back.out(1.6)"}},{at:.3f});')
            self.tw(f'tl.fromTo("#{sid}-c{i}",{{borderColor:"rgba(232,194,104,.25)",boxShadow:"0 0 0 rgba(232,194,104,0)"}},'
                    f'{{borderColor:"#F2C14E",boxShadow:"0 0 10px rgba(242,193,78,.9),0 0 26px rgba(242,193,78,.45)",duration:.3}},{at + 0.05:.3f});')
            self.cue("click", at)
            if i + 1 < len(items):
                nxt = t0 + float(ats[i + 1] if i + 1 < len(ats) else 0.3 + 0.8 * (i + 1))
                self.tw(f'tl.to("#{sid}-c{i}",{{opacity:.55,borderColor:"rgba(232,194,104,.2)",boxShadow:"0 0 0 rgba(0,0,0,0)",duration:.3}},{nxt:.3f});')
                self.tw(f'tl.to("#{sid}-k{i}",{{opacity:1,duration:.25}},{nxt:.3f});')

    def walkthrough(self, t0, dur, data, how="rise"):
        """2026-11-12 (owner, modelled on Outskill): steps are shown IN the real product, not as text. The
        product's own page sits in a browser frame; for each step the camera moves to the exact button, field or
        setting, the cursor glides there and clicks, everything else dims, and a numbered badge names the step."""
        sid = self._id("walk")
        steps = data["steps"]
        beside = getattr(self, "light", False) and self.fmt == "long"      # 2026-12-25: Goli stands at the right of the light stage
        fw = (1230 if beside else 1500) if self.fmt == "long" else 940
        page_w = float(data.get("page_width", 1440))
        k = fw / page_w
        with Image.open(data["image"]) as im:
            img_h = fw * im.height / im.width
        bar, head = 44, 70 if data.get("heading") else 0
        ph = min(img_h, fw * (0.62 if self.fmt == "long" else 1.1), self.h - 160 - bar - head)
        fx = 80 if beside else (self.w - fw) // 2
        fy = (max(70 + head, (900 - ph - bar + head) / 2) if beside else (self.h - ph - bar + head) / 2) if self.fmt == "long" else 170 + head
        z = 2.5 if self.fmt == "long" else 2.2       # close enough to read the button itself
        cur = 46 / z
        marks = ""
        tw = []
        prev = None
        for i, st in enumerate(steps):
            x, y, w, h = (v * k for v in st["rect"])
            at = t0 + float(st["at"])
            ox, oy = x + w / 2, y + h / 2
            px = min(max(fw / 2 - ox * z, fw - fw * z), 0)
            py = min(max(ph / 2 - oy * z, ph - img_h * z), 0)
            move = max(t0 + 0.35, at - 0.75)
            tw.append(f'tl.to("#{sid}-pg",{{x:{px:.0f},y:{py:.0f},scale:{z},duration:{min(.7, at - move):.2f},'
                      f'ease:"power3.inOut"}},{move:.3f});')
            # the cursor glides from the last step (or in from the corner) and clicks
            cx, cy = x + min(w, 260) * 0.5, y + h * 0.6
            frm = prev or (cx + 160, cy + 120)
            tw.append(f'tl.fromTo("#{sid}-cur",{{x:{frm[0]:.0f},y:{frm[1]:.0f},opacity:1}},{{x:{cx:.0f},y:{cy:.0f},'
                      f'duration:.55,ease:"power2.inOut",immediateRender:{str(i == 0).lower()}}},{at - 0.6:.3f});')
            tw.append(f'tl.fromTo("#{sid}-cur svg",{{scale:1}},{{scale:.78,duration:.08,yoyo:true,repeat:1,'
                      f'immediateRender:false}},{at - 0.05:.3f});')
            marks += (f'<div id="{sid}-rip{i}" style="position:absolute;left:{cx - 22 / z * 2:.0f}px;top:{cy - 22 / z * 2:.0f}px;'
                      f'width:{88 / z:.0f}px;height:{88 / z:.0f}px;border-radius:50%;border:{4 / z:.1f}px solid #E8C268;opacity:0"></div>')
            tw.append(f'tl.fromTo("#{sid}-rip{i}",{{scale:.3,opacity:1}},{{scale:1.9,opacity:0,duration:.45,ease:"power2.out"}},{at:.3f});')
            # the spotlight: everything but the target dims; a gold frame sits round it
            pad = 8 / z
            marks += (f'<div id="{sid}-sp{i}" style="position:absolute;left:{x - pad:.0f}px;top:{y - pad:.0f}px;'
                      f'width:{w + 2 * pad:.0f}px;height:{h + 2 * pad:.0f}px;border-radius:{10 / z:.0f}px;'
                      f'border:{4 / z:.1f}px solid #E8C268;box-shadow:0 0 0 4000px rgba(5,6,10,.58),0 0 {24 / z:.0f}px rgba(232,194,104,.7);opacity:0"></div>')
            tw.append(f'tl.fromTo("#{sid}-sp{i}",{{opacity:0}},{{opacity:1,duration:.3}},{at + 0.02:.3f});')
            # the badge: the step's number and its words, beside the target (below when there is no room)
            fs = 40 / z
            # the badge goes where the viewer can see it: right of the target when it fits inside the frame on
            # screen, else under it, pulled left so it never runs past the frame's edge
            bw = (len(st["label"]) * 0.6 * fs + fs * 1.7 + 50 / z) * z           # its width on screen
            sx = px + (x + w) * z                                                  # target's right edge on screen
            if sx + 18 + bw < fw - 16:
                bx, by = x + w + 18 / z, oy - fs * .85
            else:
                bx, by = max(-px / z + 16 / z, min(x, (fw - 16 - bw - px) / z)), y + h + 14 / z
            marks += (f'<div id="{sid}-b{i}" style="position:absolute;left:{bx:.0f}px;top:{by:.0f}px;display:flex;'
                      f'align-items:center;gap:{10 / z:.0f}px;white-space:nowrap;opacity:0">'
                      f'<div style="width:{fs * 1.7:.0f}px;height:{fs * 1.7:.0f}px;border-radius:50%;background:#E8C268;color:#07080B;'
                      f'display:grid;place-items:center;font:900 {fs:.0f}px Poppins">{i + 1}</div>'
                      f'<div style="background:rgba(10,11,16,.92);border:{2 / z:.1f}px solid rgba(232,194,104,.6);'
                      f'border-radius:{12 / z:.0f}px;padding:{8 / z:.0f}px {16 / z:.0f}px;font:800 {fs:.0f}px Poppins;color:#fff">'
                      f'{_e(st["label"])}</div></div>')
            tw.append(f'tl.fromTo("#{sid}-b{i}",{{x:{-20 / z:.0f},opacity:0}},{{x:0,opacity:1,duration:.35,ease:"back.out(1.8)"}},{at + 0.12:.3f});')
            if i + 1 < len(steps):
                nxt = t0 + float(steps[i + 1]["at"]) - 0.75
                tw.append(f'tl.to(["#{sid}-sp{i}","#{sid}-b{i}"],{{opacity:0,duration:.25}},{max(at + 0.5, nxt - 0.1):.3f});')
            self.cue("click", at)
            prev = (cx, cy)
        marks += (f'<div id="{sid}-cur" style="position:absolute;left:0;top:0;width:{cur:.0f}px;height:{cur:.0f}px;'
                  f'opacity:0;z-index:5"><svg viewBox="0 0 24 24" width="{cur:.0f}" height="{cur:.0f}" style="transform-origin:0 0">'
                  f'<path d="M4 2 L4 19 L8.5 15 L11.5 22 L14.5 20.6 L11.6 13.8 L18 13.8 Z" fill="#fff" stroke="#111" '
                  f'stroke-width="1.6" stroke-linejoin="round"/></svg></div>')
        chrome = (f'<div class="bar"><div class="dot" style="background:#ff5f57"></div><div class="dot" '
                  f'style="background:#febc2e"></div><div class="dot" style="background:#28c840"></div>'
                  f'<div class="url">{_e(data.get("url", ""))}</div></div>')
        img = self.asset(data["image"])
        inner = (f'<div class="frame" id="{sid}-f" style="left:{fx}px;top:{fy:.0f}px;width:{fw}px;height:{ph + bar:.0f}px;'
                 f'border:1.5px solid rgba(232,194,104,.55);box-shadow:0 30px 90px rgba(0,0,0,.7),0 0 60px rgba(232,194,104,.18)">'
                 f'{chrome}<div class="page" style="top:{bar}px"><div id="{sid}-pg" style="position:absolute;left:0;top:0;'
                 f'width:{fw}px;height:{img_h:.0f}px;transform-origin:0 0"><img src="{img}">{marks}</div></div></div>')
        if data.get("heading"):
            inner += (f'<div class="chip" id="{sid}-h" style="position:absolute;left:{fx}px;top:{fy - 64:.0f}px;'
                      f'font-size:28px">{_e(data["heading"])}</div>')
        self.scene(sid, t0, dur, inner)
        self.tw(f'tl.fromTo("#{sid}-f",{{scale:.7,y:60,opacity:.4}},{{scale:1,y:0,opacity:1,duration:.55,ease:"back.out(1.3)"}},{t0:.3f});')
        self.cue("whoosh", t0)
        self.tweens.extend(tw)

    def _safe_in(self, left, top, cw, ch):
        """The phone-safe frame (layout.SAFE) as margins inside a canvas placed at (left, top): labels and callouts
        stay inside it (owner 2026-11-27: "some blocks had cut edges")."""
        from .layout import SAFE
        x0, y0, x1, y1 = SAFE.get(self.fmt, SAFE["long"])
        return [round(max(0, x0 - left)), round(max(0, (left + cw) - x1)), round(max(0, y0 - top)), round(max(0, (top + ch) - y1))]

    def hero3d(self, t0, dur, data, how="rise"):
        """Owner 2026-11-26 ("the robot is very stupid ... make it beautiful"): a real Blender-built model (robot,
        padlock, shield, cloud, database, brain, key, globe; assets/edit/hero) in studio light, its accent parts in the
        colour of the thing the line names, the move on the spoken word, callouts on named parts
        (assets/edit/g3d/hero3d.js). The film waits for the model to load."""
        sid = self._id("hero")
        self.uses_three = True
        self.uses_hero = True
        long = self.fmt == "long"
        cw, ch = (1500, 940) if long else (1000, 1100)
        at = float(data.get("at", 1.0))
        name = data.get("_model") or hero_for(data)
        said = [c for c in (data.get("colors") or []) if re.fullmatch(r"#[0-9A-Fa-f]{6}", str(c))]
        opts = {"at": at, "move": str(data.get("move") or "own"), "lead": data.get("lead") or "", "base": "./hero",
                "color": data.get("color") or (said[0] if said else "") or thing_color(data.get("label"), data.get("lead"), json.dumps(data.get("object")),
                                                           " ".join(w for a, w in getattr(self, "spoken", []) if t0 <= a < t0 + dur)),
                "callouts": [{"text": c.get("text", "")} for c in (data.get("callouts") or []) if isinstance(c, dict)]}
        opts["safe"] = self._safe_in((self.w - cw) / 2, self.cy - ch / 2, cw, ch)
        yaw0, sweep = [(-0.6, 0.55), (0.45, -0.5), (-0.25, 0.4), (0.75, -0.45)][int(data.get("view") or 0) % 4]
        pos = f'position:absolute;left:{(self.w - cw) / 2:.0f}px;top:{self.cy - ch / 2:.0f}px;width:{cw}px;height:{ch}px'
        inner = (f'<canvas id="{sid}-cv" width="{cw}" height="{ch}" style="{pos}"></canvas>'
                 f'<svg id="{sid}-ov" viewBox="0 0 {cw} {ch}" width="{cw}" height="{ch}" style="{pos};overflow:visible"></svg>'
                 f'<script type="module">import {{ mount }} from "./three/g3d/hero3d.js";'
                 f'window.__g3d = window.__g3d || {{}}; window.__liveWaits = window.__liveWaits || [];'
                 f'window.__liveWaits.push(mount(document.getElementById("{sid}-cv"), {json.dumps(name)}, '
                 f'Object.assign({json.dumps(opts)}, {{overlay: document.getElementById("{sid}-ov")}}))'
                 f'.then((r) => {{ window.__g3d["{sid}"] = r; r(0, {yaw0}, 0); }}));</script>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        self.tw(f'(function(){{var o={{s:0}};tl.fromTo(o,{{s:0}},{{s:{dur:.3f},duration:{dur:.3f},ease:"none",onUpdate:function(){{'
                f'var f=window.__g3d&&window.__g3d["{sid}"];if(!f)return;var m=Math.min(1,Math.max(0,(o.s-{at:.3f})/1.2));'
                f'var s_=o.s,y_={yaw0}+{sweep}*s_/{dur:.3f};__g3dLater("{sid}",function(){{f(m,y_,s_);}});}}}},{t0:.3f});}})();')
        self.cue("riser", t0 + at - 0.8)
        self.cue("impact", t0 + at)

    def object3d(self, t0, dur, data, how="rise"):
        """2026-11-13 (owner): a real device in clear glass with lit edges and one gold part (the one the story is
        about), turning slowly; its move (lid opens, server slides out, chip lid lifts...) lands on the spoken word.
        Rendered by three.js in the video itself (assets/edit/g3d/glass3d.js)."""
        if hero_for(data):          # owner 2026-11-26: a real Blender model when we have one for the thing
            return self.hero3d(t0, dur, data, how)
        # owner 2026-12-15: only the 3D objects on golidee.com/free (the 5 glass devices, the 8 hero models, the
        # metaphors); free CC0 models and things built from boxes are out of the code
        if str(data.get("object", "")) not in GLASS_DEVICES:
            raise ValueError(f"3D object '{data.get('object')}' is not one of the website's objects")
        sid = self._id("g3d")
        self.uses_three = True
        long = self.fmt == "long"
        cw, ch = (1500, 940) if long else (1000, 1100)
        at = float(data.get("at", 1.0))
        label = (f'<div class="label" style="position:absolute;left:0;right:0;top:{self.cy + ch / 2 - 40:.0f}px;'
                 f'text-align:center;font-size:40px;color:#E8C268">{_e(data["label"])}</div>') if data.get("label") else ""
        move3d = str(data.get("move") or "own")
        if move3d == "rise":           # it builds up from nothing: start early so the frame is never empty
            at = min(at, 0.35)
        opts = {"at": at, "callouts": data.get("callouts") or [], "lead": data.get("lead") or "",
                "look": data.get("look") or getattr(self, "look", "glass"), "move": move3d,
                "parts": data.get("parts") or [], "view": int(data.get("view") or 0),
                "keys": str(data.get("keys") or "none"), "file": data.get("file") or None,
                "safe": self._safe_in((self.w - cw) / 2, self.cy - ch / 2, cw, ch)}
        shot = ""
        if data.get("screen") and Path(data["screen"]).exists():
            # the real picture for the device's screen (owner 2026-11-25), loaded in the page before the first frame
            opts["screen"] = f"{sid}-scr"
            shot = f'<img id="{sid}-scr" src="{self.asset(Path(data["screen"]))}" style="display:none">'
        # each showing turns its own way (owner 2026-11-25: "same way" every time)
        yaw0, sweep = [(-0.6, 0.55), (0.45, -0.5), (-0.25, 0.4), (0.75, -0.45)][opts["view"] % 4]
        if opts["file"]:            # a file faces the viewer so its lines can be read: a small turn only
            yaw0, sweep = [(-0.22, 0.16), (0.2, -0.14)][opts["view"] % 2]
        pos = f'position:absolute;left:{(self.w - cw) / 2:.0f}px;top:{self.cy - ch / 2:.0f}px;width:{cw}px;height:{ch}px'
        inner = (f'<canvas id="{sid}-cv" width="{cw}" height="{ch}" style="{pos}"></canvas>'
                 f'<svg id="{sid}-ov" viewBox="0 0 {cw} {ch}" width="{cw}" height="{ch}" style="{pos};overflow:visible"></svg>{label}{shot}'
                 f'<script type="module">import {{ mount }} from "./three/g3d/glass3d.js";'
                 f'window.__g3d = window.__g3d || {{}};'
                 f'const r = mount(document.getElementById("{sid}-cv"), {json.dumps(data["object"])}, '
                 f'Object.assign({json.dumps(opts)}, {{overlay: document.getElementById("{sid}-ov")}}));'
                 f'window.__g3d["{sid}"] = r; r(0, {yaw0}, 0);</script>')
        # owner 2026-12-08: the laptop push-in: a laptop showing the real page ends with the camera diving into its
        # screen, and the page itself fills the frame (a framed card, the source still named on it)
        push = (str(data.get("object")) == "laptop" and opts.get("screen") and dur >= 3.0)
        if push:
            pw, ph = (1500, 900) if long else (940, 600)
            inner += (f'<div id="{sid}-pg" style="position:absolute;left:{(self.w - pw) / 2:.0f}px;top:{self.cy - ph / 2:.0f}px;'
                      f'width:{pw}px;height:{ph}px;border-radius:18px;overflow:hidden;opacity:0;border:2px solid rgba(232,194,104,.6);'
                      f'box-shadow:0 30px 90px rgba(0,0,0,.7)"><img src="{self.asset(Path(data["screen"]))}" '
                      f'style="width:100%;height:100%;object-fit:cover;object-position:top"></div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        if push:
            p0 = t0 + dur - 1.1
            self.tw(f'tl.to("#{sid}-cv,#{sid}-ov",{{scale:2.6,opacity:.0,duration:.75,ease:"power2.in",'
                    f'transformOrigin:"50% 42%"}},{p0:.3f});')
            self.tw(f'tl.fromTo("#{sid}-pg",{{scale:.38,opacity:0}},{{scale:1,opacity:1,duration:.6,ease:"power3.out"}},'
                    f'{p0 + 0.3:.3f});')
            self.cue("whoosh", p0)
        move = {"explode": 1.4, "assemble": 1.4, "rise": 1.8, "spin": 1.6}.get(move3d, 0.9)
        self.tw(f'(function(){{var o={{s:0}};tl.fromTo(o,{{s:0}},{{s:{dur:.3f},duration:{dur:.3f},ease:"none",onUpdate:function(){{'
                f'var f=window.__g3d&&window.__g3d["{sid}"];if(!f)return;var m=Math.min(1,Math.max(0,(o.s-{at:.3f})/{move}));'
                f'm=m*m*(3-2*m);var s_=o.s,y_={yaw0}+{sweep}*s_/{dur:.3f};__g3dLater("{sid}",function(){{f(m,y_,s_);}});}}}},{t0:.3f});}})();')
        self.cue("riser", t0 + at - 0.8)
        self.cue("impact", t0 + at)
        self.cue("shimmer", t0 + at + 0.5)

    def recipe_clip(self, t0, dur, data, how="rise"):
        """2026-11-17 (owner): a film-quality 3D scene written for this beat from a Futurepedia style recipe
        (edit/recipes.py), rendered before as a clip, shown in a dark frame. The video sits at the top level of the
        composition (a timed video may not sit inside a timed scene) at the frame's place on screen."""
        sid = self._id("recipe")
        if data.get("full") and (self.fmt == "long" or data.get("written")):
            # owner 2026-12-16 ("the video is made with the repo's shots"): a ShotCraft shot IS the picture: full frame,
            # no frame around it, no Goli beside it
            self.scene(sid, t0, dur, "")
            vid = f"{sid}-v"
            name = self.asset(Path(data["video"]))
            self.parts.append(f'<video id="{vid}" class="clip" src="{name}" muted playsinline data-start="{t0:.3f}" '
                              f'data-duration="{dur:.3f}" data-volume="0" style="position:absolute;left:0;top:0;'
                              f'width:{self.w}px;height:{self.h}px;object-fit:cover"></video>')
            if data.get("written"):
                return                      # 2026-12-22: a written scene opens itself; a fade here would flash the dark set
            if how == "dive":
                self.tw(f'tl.fromTo("#{vid}",{{scale:.32,y:{-self.h * 0.12:.0f},opacity:.7}},'
                        f'{{scale:1,y:0,opacity:1,duration:.55,ease:"power3.inOut"}},{t0:.3f});')
                self.cue("whoosh", t0)
            else:
                self.tw(f'tl.fromTo("#{vid}",{{x:{self.w * 0.08:.0f},opacity:.6}},{{x:0,opacity:1,duration:.4,ease:"power2.out"}},{t0:.3f});')
            return
        vw, vh = data.get("size") or ((1600, 900) if self.fmt == "long" else (1000, 1000))
        # owner 2026-12-22: a repo shot beside the standing Goli is a large frame (1344 px wide on screen after
        # Goli's zone), not the small card of a style scene
        fw = (1600 if data.get("big") else 1500) if self.fmt == "long" else 940
        fh = fw * vh / vw
        fx, fy = (self.w - fw) / 2, self.cy - fh / 2 - (20 if self.fmt == "long" else 0)
        fr = data.get("frame")      # owner 2026-12-15: a clip in a light look sits in a frame of its own colours
        if fr:
            look = (f'background:{fr["bg"]};border:2px solid {fr["accent"]}55;'
                    f'box-shadow:0 30px 80px {fr["shadow"]}55,0 0 0 1px rgba(255,255,255,.6) inset,0 0 50px {fr["accent"]}33')
        else:
            look = ('background:#050607;border:2px solid rgba(232,194,104,.55);'
                    'box-shadow:0 30px 90px rgba(0,0,0,.7),0 0 60px rgba(232,194,104,.18)')
        inner = (f'<div class="frame" id="{sid}-f" style="left:{fx:.0f}px;top:{fy:.0f}px;width:{fw}px;height:{fh:.0f}px;'
                 f'{look}"></div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        # the same place on screen as the frame, after the scene's own zone scaling (Goli's quarter on the right)
        k = 0.84 * getattr(self, "_boost", 1.0) if self.zone and self.fmt == "long" else getattr(self, "_boost", 1.0)
        ox, oy = (0.02 * self.w, self.h / 2) if self.zone and self.fmt == "long" else (self.w / 2, self.h / 2)
        x, y, w, h = ox + (fx - ox) * k, oy + (fy - oy) * k, fw * k, fh * k
        name = self.asset(Path(data["video"]))
        vid = f"{sid}-v"
        self.parts.append(f'<video id="{vid}" class="clip" src="{name}" muted playsinline data-start="{t0:.3f}" '
                          f'data-duration="{dur:.3f}" data-volume="0" style="position:absolute;left:{x:.0f}px;top:{y:.0f}px;'
                          f'width:{w:.0f}px;height:{h:.0f}px;object-fit:cover;border-radius:14px"></video>')
        # owner 2026-12-08: no fade to black at either end of a clip (it left an empty black frame between blocks)
        self.tw(f'tl.fromTo("#{vid}",{{opacity:.5,scale:.94}},{{opacity:1,scale:1,duration:.3,ease:"power3.out"}},{t0:.3f});')
        self.cue("whoosh", t0)
        sounds = {"part": "shimmer", "flow": "whoosh"}     # no impact: that is for a big number only (Shorts rule)
        for e in data.get("events") or []:
            if e.get("what") in sounds and 0.3 <= float(e.get("t", 0)) < dur - 0.2:
                self.cue(sounds[e["what"]], t0 + float(e["t"]))

    def puppet_clip(self, t0, dur, data, how="rise"):
        """2026-11-17 (owner): a beat about people as one ReachMora puppet shot (stickman/scene.py), rendered before,
        in the same dark frame as a style scene."""
        self.recipe_clip(t0, dur, dict(data, events=[]), how)

    # x, y, w, h of a finished video's panel. Long: it ends 12 px before Goli's box (x = 1920 - 459 + 20 = 1481), so
    # the two never overlap (owner 2026-11-17: no collision in anything)
    # 2026-11-21 (owner, "fix the collision"): Goli's point reached 169 px into the 1445-wide panel; the panel is
    # 1286 wide (16:9) and Goli stands 20 px further right, so every pose clears the frame (tests measure the sprites)
    STAGE = {"long": (24, 178, 1286, 723), "short": (350, 60, 700, 1244)}

    def stage_video(self, t0, dur, data, how="cut"):
        """2026-11-17 (owner): a finished video (a Stickman video) playing in a dark frame, with Goli beside it as the
        explainer. Long: the panel on the left, Goli on the right facing it. Short: the panel at the top right, Goli
        standing at the bottom left in front of its corner. The video sits at the top level of the composition."""
        sid = self._id("stage")
        x, y, w, h = data.get("rect") or self.STAGE[self.fmt]
        inner = (f'<div class="frame" id="{sid}-f" style="left:{x - 6}px;top:{y - 6}px;width:{w + 12}px;height:{h + 12}px;'
                 f'background:#050607;border:2px solid rgba(232,194,104,.5);border-radius:18px;'
                 f'box-shadow:0 30px 90px rgba(0,0,0,.7)"></div>')
        self.scene(sid, t0, dur, inner)
        name = self.asset(Path(data["video"]))
        self.parts.append(f'<video id="{sid}-v" class="clip" src="{name}" muted playsinline data-start="{t0:.3f}" '
                          f'data-duration="{dur:.3f}" data-volume="0" style="position:absolute;left:{x}px;top:{y}px;'
                          f'width:{w}px;height:{h}px;object-fit:cover;border-radius:14px"></video>')

    def metaphor3d(self, t0, dur, data, how="rise"):
        """Owner 2026-11-26 ("rebuild in 3D and make them colour match to a said thing"): the nine metaphors as real
        3D scenes in studio light (assets/edit/g3d/metaphor3d.js); each thing takes the colour of what it names (a
        brand's own colour, a colour word), the move lands on the spoken word, the words ride on labels pinned to the
        parts. The film waits for the scene to load."""
        sid = self._id("meta3d")
        self.uses_three = True
        self.uses_hero = True
        self.uses_meta3d = True
        long = self.fmt == "long"
        cw, ch = ((1440 if self.zone else 1640), 900) if long else (1000, 1000)
        at = float(data.get("at", 1.0))
        args = {k: v for k, v in data.items() if k not in ("kind", "at", "goli_zone", "heading")}
        colors = {}
        # owner 2026-12-01 ("multicoloured according to what the storyboard is saying, not just yellow"): each thing
        # takes the storyboard's colour for it (in order: left, right, items, label), else its brand's colour, else
        # the next colour of the house palette; gold stays for the label (the one thing the story is about)
        keys = [k for k in ("left", "right") if args.get(k)] + [f"item{i}" for i in range(len(args.get("items") or []))] + \
               (["label"] if args.get("label") else [])
        said = [str(c) for c in (args.pop("colors", None) or []) if re.fullmatch(r"#[0-9A-Fa-f]{6}", str(c))]
        texts = {k: args.get(k) for k in ("left", "right", "label")}
        texts.update({f"item{i}": it for i, it in enumerate(args.get("items") or [])})
        n = 0
        for i, k in enumerate(keys):
            if i < len(said):
                colors[k] = said[i]
            elif thing_color(texts.get(k)) != "#E8C268":
                colors[k] = thing_color(texts.get(k))
            elif k != "label":
                colors[k] = PALETTE[n % len(PALETTE)]; n += 1
        # owner 2026-11-26: real logos for apps and models, matching icons for kinds of things, the written prompt
        from .thing_icons import pictures
        pics = pictures(args)
        for k, pic in pics.items():
            if pic.get("kind") == "logo":
                colors[k] = pic["color"]
        head = (f'<div class="label" style="position:absolute;left:0;right:0;top:{max(40, self.cy - ch / 2 - 40):.0f}px;'
                f'text-align:center;font-size:36px">{_e(data["heading"])}</div>') if data.get("heading") else ""
        left = 60 if self.zone and long else (self.w - cw) / 2
        pos = f'position:absolute;left:{left:.0f}px;top:{self.cy - ch / 2 + 20:.0f}px;width:{cw}px;height:{ch}px'
        inner = (f'{head}<canvas id="{sid}-cv" width="{cw}" height="{ch}" style="{pos}"></canvas>'
                 f'<svg id="{sid}-ov" viewBox="0 0 {cw} {ch}" width="{cw}" height="{ch}" style="{pos};overflow:visible"></svg>'
                 f'<script type="module">import {{ mount }} from "./three/g3d/metaphor3d.js";'
                 f'window.__g3d = window.__g3d || {{}}; window.__liveWaits = window.__liveWaits || [];'
                 f'window.__liveWaits.push(mount(document.getElementById("{sid}-cv"), {json.dumps(data["kind"])}, {json.dumps(args)}, '
                 f'{{at: {at}, base: "./hero", colors: {json.dumps(colors)}, pictures: {json.dumps(pics)}, '
                 f'prompt: {json.dumps(str(data.get("prompt") or ""))}, safe: {json.dumps(self._safe_in(left, self.cy - ch / 2 + 20, cw, ch))}, '
                 f'overlay: document.getElementById("{sid}-ov")}})'
                 f'.then((r) => {{ window.__g3d["{sid}"] = r; r(0); }}));</script>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        self.tw(f'(function(){{var o={{s:0}};tl.fromTo(o,{{s:0}},{{s:{dur:.3f},duration:{dur:.3f},ease:"none",onUpdate:function(){{'
                f'var f=window.__g3d&&window.__g3d["{sid}"];if(f){{var s_=o.s;__g3dLater("{sid}",function(){{f(s_);}});}}}}}},{t0:.3f});}})();')
        self.cue("impact", t0 + at)

    def metaphor(self, t0, dur, data, how="rise"):
        """2026-11-13 (owner): an idea as a moving picture (scales, a lock, a magnifier, a funnel...), landing on
        the spoken word; drawn in code (edit/metaphors.py)."""
        from . import metaphors
        if data["kind"] in metaphors.KINDS and HERO_DIR.exists() and not data.get("flat"):
            return self.metaphor3d(t0, dur, data, how)     # owner 2026-11-26: rebuilt in 3D, in the named things' colours
        sid = self._id("meta")
        kind = data["kind"]
        at = float(data.get("at", 1.0))
        args = {k: v for k, v in data.items() if k not in ("kind", "at", "goli_zone", "heading")}
        svg, tweens, cues = metaphors.DRAW[kind](sid, at, **args)
        width = (1440 if self.zone else 1640) if self.fmt == "long" else 1000     # drawn large: the idea fills the proof area
        height = width * metaphors.H / metaphors.W
        head = (f'<div class="label" style="position:absolute;left:0;right:0;top:{max(40, self.cy - height / 2 - 60):.0f}px;'
                f'text-align:center;font-size:36px">{_e(data["heading"])}</div>') if data.get("heading") else ""
        inner = (f'{head}<svg viewBox="0 0 {metaphors.W} {metaphors.H}" width="{width}" height="{height:.0f}" '
                 f'style="position:absolute;left:{(60 if self.zone and self.fmt == "long" else (self.w - width) / 2):.0f}px;top:{self.cy - height / 2 + 20:.0f}px;overflow:visible">'
                 f'{svg}</svg>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        for tw in tweens:      # the library times from the scene start; move it onto the timeline
            self.tw(_shift(tw, t0))
        for kind_, t in cues:
            self.cue(kind_, t0 + t)
        self.drift(sid, t0, dur, 0.008)

    def terminal(self, t0, dur, data, how="rise"):
        """2026-11-13 (owner, modelled on Outskill): a REAL run. The commands are typed, the output the run really
        printed comes in with its real rhythm (sped up to fit, and the real time is shown), the window scrolls like
        a terminal, the line that proves the point lights up gold, and a check lands when it worked."""
        sid = self._id("term")
        long = self.fmt == "long"
        fw = (1380 if self.zone else 1500) if long else 960      # with Goli beside it, the window keeps clear of him
        lh, fs = (50, 36) if long else (50, 34)
        if data.get("shown"):
            lh, fs = (66, 46) if long else (58, 40)   # a command to copy: big enough to read and type from
        # owner 2026-11-25: code is shown whole, inside its frame with room at the edges: a line longer than the
        # window wraps onto the next rows (never cut at the frame), and the long lines shrink the type first
        cols = int((fw - 56 - 24) / (fs * 0.6))
        longest = max((len(str(r.get("text") or "")) + (2 if r.get("kind") == "cmd" else 0) for r in data["rows"]), default=0)
        if longest > cols and fs > 28:
            fs = max(28, int((fw - 56 - 24) / (0.6 * min(longest, int(cols * 1.25)))))
            lh = int(fs * 1.4)
            cols = int((fw - 56 - 24) / (fs * 0.6))
        rows, remap = [], {}
        for i, r in enumerate(data["rows"]):
            text = str(r.get("text") or "")
            width = cols - (2 if r.get("kind") == "cmd" else 0)
            import textwrap
            chunks = textwrap.wrap(text, width, break_long_words=True, break_on_hyphens=False,
                                   subsequent_indent="", drop_whitespace=True) or [""]
            remap[i] = len(rows)
            for j, c in enumerate(chunks):
                rows.append(dict(r, text=c) if j == 0 else {"kind": "out", "text": "  " + c, "t": r.get("t", 0.0),
                                                            "wrap": True})
        lit = set()
        if isinstance(data.get("mark"), int) and data["mark"] in remap:
            m0 = remap[data["mark"]]
            m1 = remap.get(data["mark"] + 1, len(rows))
            lit = set(range(m0, m1))                       # a wrapped proving line is lit on all its rows
            data = dict(data, mark=m0)
        # a Short's window is sized to its rows and sits in the proof area on top (owner 2026-11-25: framed like long)
        visible = 12 if long else max(6, min(14, len(rows) + 1))
        if data.get("shown"):
            visible = max(4, min(10, len(rows) + 2))
        fh = lh * visible + 40
        fx, fy = ((70 if self.zone and long else (self.w - fw) // 2),
                  max(70, (self.h - fh - 50) // 2) if long else max(200, self.cy - fh // 2))
        cmds = [i for i, r in enumerate(rows) if r["kind"] == "cmd"]
        bounds = cmds + [len(rows)]
        real = sum(max((r["t"] for r in rows[c + 1:bounds[j + 1]]), default=0.0) for j, c in enumerate(cmds))
        typing = 0.55
        avail = max(0.8, dur - 0.6 - typing * len(cmds) - 1.0)
        k = min(1.0, avail / real) if real > 0 else 1.0
        clock, at, base = t0 + 0.6, [], t0 + 0.6
        for i, r in enumerate(rows):
            if r["kind"] == "cmd":
                clock = (at[-1] + 0.25) if at else clock
                at.append(clock)
                base = clock + typing
            else:
                at.append(base + r["t"] * k)
        if data.get("shown"):
            # owner 2026-12-05: a command he tells the viewer to type is typed as he says it (the row's own time)
            typing = 0.75
            last = t0 + 0.3
            for i, r in enumerate(rows):
                if r["kind"] == "cmd" and r.get("at") is not None:
                    at[i] = max(last, t0 + float(r["at"]))
                elif r["kind"] != "cmd":
                    at[i] = max(at[i], last + 0.2)
                last = at[i] + (typing if r["kind"] == "cmd" else 0.05)
        if at and at[-1] > t0 + dur - 0.9:          # never past the end: squeeze the tail evenly
            sq = (t0 + dur - 0.9 - t0 - 0.6) / max(0.1, at[-1] - t0 - 0.6)
            at = [t0 + 0.6 + (a - t0 - 0.6) * sq for a in at]
        body = ""
        for i, r in enumerate(rows):
            mark = i in lit
            text = _e(r["text"]) or "&nbsp;"
            if r["kind"] == "cmd":
                body += (f'<div id="{sid}-r{i}" style="height:{lh}px;white-space:pre;opacity:0">'
                         f'<span style="color:#7EE787">{"&gt; " if r["text"].startswith("/") else "$ "}</span><span id="{sid}-c{i}" style="display:inline-block;'
                         f'overflow:hidden;vertical-align:top;white-space:pre;width:0">{text}</span></div>')
            else:
                body += (f'<div id="{sid}-r{i}" style="height:{lh}px;white-space:pre;overflow:hidden;opacity:0;'
                         f'color:{"#0B0E16" if mark else "#C9D1D9"};{"background:#E8C268;border-radius:6px;font-weight:800;" if mark else ""}'
                         f'padding:0 8px;margin:0 -8px">{text}</div>')
        title = _e(data.get("title", ""))
        real_txt = ("type this" if data.get("shown") else
                    f"real run · {real:.1f} s" if real >= 1 else "real run")
        inner = (f'<div class="frame" id="{sid}-f" style="left:{fx}px;top:{fy}px;width:{fw}px;height:{fh + 50}px;background:#0D1117;'
                 f'border:1.5px solid rgba(232,194,104,.5);box-shadow:0 30px 90px rgba(0,0,0,.7)">'
                 f'<div class="bar"><div class="dot" style="background:#ff5f57"></div><div class="dot" style="background:#febc2e">'
                 f'</div><div class="dot" style="background:#28c840"></div><div class="url" style="font-family:monospace">'
                 f'{title} — {real_txt}</div></div>'
                 f'<div style="position:absolute;left:28px;right:28px;top:62px;bottom:20px;overflow:hidden">'
                 f'<div id="{sid}-b" style="font:500 {fs}px/{lh}px monospace;position:absolute;left:0;right:0;top:0">{body}</div></div>'
                 f'<div id="{sid}-ok" style="position:absolute;right:26px;bottom:20px;width:64px;height:64px;border-radius:50%;'
                 f'background:#28c840;display:grid;place-items:center;opacity:0"><svg width="38" height="38" viewBox="0 0 24 24">'
                 f'<path d="M4 12.5l5 5L20 6.5" fill="none" stroke="#0B0E16" stroke-width="3.4" stroke-linecap="round"/></svg></div></div>')
        if data.get("enter_at") is not None:
            inner = inner[:-6] + (f'<div id="{sid}-enter" style="position:absolute;right:30px;bottom:22px;width:190px;'
                                  f'height:70px;border-radius:14px;background:#F4F1EA;color:#0B0E16;font:800 30px Inter,'
                                  f'Poppins;display:grid;place-items:center;box-shadow:0 7px 0 #8a8578;opacity:0">'
                                  f'Enter ⏎</div></div>')
        self.scene(sid, t0, dur, inner)
        self.tw(f'tl.fromTo("#{sid}-f",{{y:50,scale:.92,opacity:.4}},{{y:0,scale:1,opacity:1,duration:.45,ease:"power3.out"}},{t0:.3f});')
        self.cue("whoosh", t0)
        for i, r in enumerate(rows):
            self.tw(f'tl.set("#{sid}-r{i}",{{opacity:1}},{at[i]:.3f});')
            if r["kind"] == "cmd":
                self.tw(f'tl.to("#{sid}-c{i}",{{width:"auto",duration:{typing - 0.05:.2f},ease:"steps({max(4, len(r["text"]) // 2)})"}},{at[i]:.3f});')
                self.cue("typing", at[i])
                self.cue("click", at[i] + typing)
            if i >= visible:               # the terminal scrolls as lines arrive
                self.tw(f'tl.set("#{sid}-b",{{y:{-(i - visible + 1) * lh}}},{at[i]:.3f});')
        mark = data.get("mark")
        if isinstance(mark, int) and 0 <= mark < len(rows):
            # the camera goes to the line that proves the point and holds there
            shown = min(mark, visible - 1) if mark < visible else visible - 1
            oy = 62 + shown * lh + lh / 2
            room = (self.w * (0.74 if self.zone and long else 0.96) - fx) / max(1.0, fw)
            lean = max(1.0, min(1.25, room))
            if lean > 1.01:
                self.tw(f'tl.to("#{sid}-f",{{scale:{lean:.3f},transformOrigin:"0% {oy / (fh + 50) * 100:.1f}%",duration:.6,'
                        f'ease:"power3.inOut"}},{at[mark] + 0.1:.3f});')
            self.cue("pop", at[mark])
        if data.get("enter_at") is not None and cmds:
            # Enter pressed: a keycap flashes in the window's corner on the word
            ea = max(at[cmds[-1]] + typing, t0 + float(data["enter_at"]))
            if ea < t0 + dur - 0.3:
                self.tw(f'tl.set("#{sid}-enter",{{opacity:1}},{ea:.3f});tl.fromTo("#{sid}-enter",{{y:0,boxShadow:'
                        f'"0 7px 0 #8a8578"}},{{y:6,boxShadow:"0 1px 0 #8a8578",duration:.08,yoyo:true,repeat:1}},{ea:.3f});'
                        f'tl.to("#{sid}-enter",{{opacity:0,duration:.25}},{min(t0 + dur - 0.3, ea + 1.2):.3f});')
                self.cue("click", ea)
        if data.get("ok") and at:
            self.tw(f'tl.fromTo("#{sid}-ok",{{scale:0,opacity:0}},{{scale:1,opacity:1,duration:.35,ease:"back.out(2.2)"}},{at[-1] + 0.3:.3f});')
            self.cue("pop", at[-1] + 0.3)
        self.drift(sid, t0, dur, 0.008)

    def headline(self, t0, dur, data, how="cut"):
        """Owner 2026-12-08 (the Outskill style): a big line said as it lands, word by word on his voice, the key word
        in gold. Only on the few big lines (hook, a number reveal, the turn): at most 2 a long video, 1 a Short."""
        sid = self._id("head")
        words = [w for w in (data.get("words") or []) if str(w.get("text") or "").strip()][:8]
        key = str(data.get("punch") or "").lower().strip(".,!?")
        long = self.fmt == "long"
        n = sum(len(str(w["text"])) for w in words) + len(words)
        fs = max(70, min(150 if long else 120, int((1300 if long else 760) * 1.7 / max(8, n))))
        spans = "".join(
            f'<span id="{sid}-w{i}" style="display:inline-block;margin:0 .14em;opacity:0;'
            f'color:{"#E8C268" if key and str(w["text"]).lower().strip(".,!?") == key else "#F4F1EA"}">{_e(str(w["text"]))}</span>'
            for i, w in enumerate(words))
        box = 1300 if long else 800
        left = (70 + (self.w * 0.74 - box) / 2) if self.zone and long else (self.w - box) / 2
        inner = (f'<div style="position:absolute;left:{left:.0f}px;top:{self.cy - fs * 1.4:.0f}px;width:{box}px;'
                 f'text-align:center;font:900 {fs}px Poppins, Inter;line-height:1.08;letter-spacing:-.02em;'
                 f'text-shadow:0 8px 30px rgba(0,0,0,.6)">{spans}</div>')
        self.scene(sid, t0, dur, inner)
        for i, w in enumerate(words):
            at = t0 + max(0.0, min(dur - 0.3, float(w.get("t") or 0.12 * i)))
            self.tw(f'tl.fromTo("#{sid}-w{i}",{{y:40,scale:.8,opacity:0}},{{y:0,scale:1,opacity:1,duration:.22,'
                    f'ease:"back.out(2)"}},{at:.3f});')
        self.drift(sid, t0, dur, 0.012)

    def keys_card(self, t0, dur, data, how="rise"):
        """Owner 2026-12-05 ("escape was shown as a door key"): the real keys on a keyboard, each pressed on the word
        that says it, the pressed key lit gold."""
        sid = self._id("keys")
        keys = [k for k in (data.get("keys") or []) if str(k.get("key") or "").strip()][:4]
        long = self.fmt == "long"
        size = 230 if long else 200
        gap = 60 if long else 36
        widths = [max(size, int(size * 0.42 * len(str(k["key"])) + 60)) if len(str(k["key"])) > 3 else size
                  for k in keys]
        room = (self.w * (0.74 if self.zone and long else 0.92))
        scale = min(1.0, room / max(1, sum(widths) + gap * (len(keys) - 1)))
        widths = [int(w * scale) for w in widths]
        h = int(size * scale)
        total = sum(widths) + int(gap * scale) * (len(keys) - 1)
        x = int(((70 + room) / 2 if self.zone and long else self.w / 2) - total / 2)
        caps = ""
        for i, (k, w) in enumerate(zip(keys, widths)):
            label = _e(str(k["key"]))
            fs = int(h * (0.42 if len(label) <= 2 else 0.3))
            caps += (f'<div id="{sid}-k{i}" style="position:absolute;left:{x}px;top:{int(self.cy - h / 2)}px;width:{w}px;'
                     f'height:{h}px;border-radius:{int(h * 0.16)}px;background:linear-gradient(#2A2F3A,#1A1E27);'
                     f'border:2px solid rgba(255,255,255,.16);box-shadow:0 {int(h * 0.07)}px 0 #0B0E16,0 30px 60px rgba(0,0,0,.55);'
                     f'display:grid;place-items:center;color:#F4F1EA;font:800 {fs}px Inter, Poppins;opacity:0">{label}</div>')
            x += w + int(gap * scale)
        self.scene(sid, t0, dur, f'<div style="position:absolute;inset:0">{caps}</div>')
        for i, k in enumerate(keys):
            at = t0 + max(0.2, min(dur - 0.5, float(k.get("at") or 0.3 + i * 0.6)))
            self.tw(f'tl.fromTo("#{sid}-k{i}",{{y:40,opacity:0}},{{y:0,opacity:1,duration:.35,ease:"back.out(1.8)"}},'
                    f'{max(t0, at - 0.45 - 0.05 * i):.3f});')
            self.tw(f'tl.to("#{sid}-k{i}",{{y:{int(h * 0.06)},background:"linear-gradient(#F0CF7C,#C99A3A)",color:"#0B0E16",'
                    f'boxShadow:"0 1px 0 #0B0E16,0 0 60px rgba(232,194,104,.55)",duration:.1}},{at:.3f});')
            self.tw(f'tl.to("#{sid}-k{i}",{{y:0,boxShadow:"0 {int(h * 0.07)}px 0 #0B0E16,0 0 40px rgba(232,194,104,.35)",'
                    f'duration:.18}},{at + 0.14:.3f});')
            self.cue("click", at)
        self.drift(sid, t0, dur, 0.008)

    def prompt_card(self, t0, dur, data, how="rise"):
        """What to type into an AI tool, typed letter by letter into a chat box, then sent."""
        sid = self._id("prompt")
        text = str(data["text"])
        cw = min(1240, self.w - 120)
        fs = 46 if self.fmt == "long" else 52
        chars = "".join(f'<span style="display:none">{_e(c)}</span>' for c in text)
        inner = (f'<div class="card" id="{sid}-c" style="position:absolute;left:50%;top:{self.cy}px;width:{cw}px;margin-left:-{cw // 2}px;'
                 f'transform:translateY(-50%);padding:34px 40px;box-sizing:border-box">'
                 f'<div class="label" style="margin-bottom:22px">{_e(data.get("tool") or "Prompt")}</div>'
                 f'<div style="display:flex;align-items:flex-end;gap:24px;background:rgba(255,255,255,.05);'
                 f'border:1.5px solid rgba(255,255,255,.14);border-radius:22px;padding:26px 28px">'
                 f'<div id="{sid}-t" style="flex:1;font:600 {fs}px/1.3 Inter, Poppins;color:#F4F1EA;min-height:{fs * 1.3:.0f}px">{chars}'
                 f'<span id="{sid}-caret" style="display:inline-block;width:4px;height:{fs:.0f}px;background:#E8C268;'
                 f'vertical-align:-6px;margin-left:3px"></span></div>'
                 f'<div id="{sid}-send" style="width:76px;height:76px;border-radius:50%;background:#E8C268;display:grid;'
                 f'place-items:center;flex:none"><svg width="34" height="34" viewBox="0 0 24 24"><path d="M12 19V5M5 12l7-7 7 7" '
                 f'stroke="#07080B" stroke-width="3" fill="none" stroke-linecap="round"/></svg></div></div></div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        start = t0 + 0.45
        typing = max(0.8, min(dur - 1.3, 0.045 * len(text)))
        word_at = data.get("word_at") or []
        if word_at and len(word_at) == len(text.split()):
            # typed as he says it (owner 2026-11-27): each word's letters appear over the moment it is spoken
            pos, k = 0, 0
            for wi, w in enumerate(text.split()):
                k = text.index(w, pos)
                at = t0 + max(0.2, float(word_at[wi]))
                n = len(w) + (1 if k + len(w) < len(text) else 0)
                self.tw(f'tl.fromTo("#{sid}-t > span:nth-child(n+{k + 1}):nth-child(-n+{k + n})",{{display:"none"}},'
                        f'{{display:"inline",duration:.001,stagger:{0.18 / max(1, n):.4f},immediateRender:true}},{at:.3f});')
                pos = k + len(w)
            start = t0 + max(0.2, float(word_at[0]))
            typing = max(0.3, min(dur - 0.6, float(word_at[-1]) + 0.2) - (start - t0))
        self.tw(f'tl.fromTo("#{sid}-caret",{{opacity:1}},{{opacity:0,duration:.01,repeat:{int(dur / 0.5)},yoyo:true,'
                f'repeatDelay:.25}},{t0:.3f});')
        send = start + typing + 0.25
        self.tw(f'tl.fromTo("#{sid}-send",{{scale:1}},{{scale:.82,duration:.09,yoyo:true,repeat:1,immediateRender:false}},{send:.3f});')
        self.tw(f'tl.fromTo("#{sid}-send",{{boxShadow:"0 0 0 0 rgba(232,194,104,.8)"}},{{boxShadow:"0 0 0 26px rgba(232,194,104,0)",'
                f'duration:.5,immediateRender:false}},{send:.3f});')
        self.cue("typing", start)
        self.cue("click", send)
        self.drift(sid, t0, dur, 0.01)

    def checklist(self, t0, dur, data, how="wipe"):
        """Items ticked off one by one, each on the word that says it."""
        sid = self._id("check")
        fs = 66 if self.fmt == "long" else 64
        rows = ""
        for i, item in enumerate(data["items"]):
            rows += (f'<div class="row" id="{sid}-i{i}" style="gap:34px;margin:34px 0;opacity:.45">'
                     f'<div style="width:72px;height:72px;border-radius:18px;border:4px solid #E8C268;display:grid;place-items:center;flex:none">'
                     f'<svg width="50" height="50" viewBox="0 0 24 24"><path id="{sid}-k{i}" d="M4 12.5l5 5L20 6.5" fill="none" '
                     f'stroke="#E8C268" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round" '
                     f'stroke-dasharray="26" stroke-dashoffset="26"/></svg></div>'
                     f'<div style="font:800 {fs}px/1.1 Poppins">{_e(item)}</div></div>')
        m = 180 if self.fmt == "long" else 70
        inner = (f'<div style="position:absolute;left:{m}px;right:{m}px;top:{self.cy}px;transform:translateY(-50%)">'
                 f'<div class="label" style="margin-bottom:18px">{_e(data.get("heading", ""))}</div>{rows}</div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        n = len(data["items"])
        for i in range(n):
            at = t0 + float((data.get("at") or [0.4 + 0.75 * j for j in range(n)])[i])
            self.tw(f'tl.to("#{sid}-i{i}",{{opacity:1,duration:.2}},{at:.3f});')
            self.tw(f'tl.to("#{sid}-k{i}",{{strokeDashoffset:0,duration:.3,ease:"power2.out"}},{at:.3f});')
            self.cue("pop", at)
        self.drift(sid, t0, dur, 0.012)

    def timeline(self, t0, dur, data, how="whip"):
        sid = self._id("time")
        pts = data["points"]                                # [{"when":..,"what":..}]
        n = len(pts)
        if self.fmt == "short":
            return self._timeline_vertical(sid, t0, dur, pts, how)
        span = self.w - 360
        dots = ""
        for i, p in enumerate(pts):
            x = 180 + span * (i / max(1, n - 1))
            dots += (f'<div id="{sid}-p{i}" style="position:absolute;left:{x - 150:.0f}px;top:410px;width:300px;text-align:center">'
                     f'<div style="width:30px;height:30px;border-radius:50%;background:#E8C268;margin:0 auto 26px;'
                     f'box-shadow:0 0 30px rgba(232,194,104,.7)"></div>'
                     f'<div style="font:900 52px Poppins">{_e(p["when"])}</div>'
                     f'<div class="label" style="font-size:28px;margin-top:10px">{_e(p["what"])}</div></div>')
        inner = (f'<div id="{sid}-line" style="position:absolute;left:180px;top:424px;height:4px;width:0;'
                 f'background:linear-gradient(90deg,#E8C268,rgba(232,194,104,.3))"></div>{dots}')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        self.tw(f'tl.to("#{sid}-line",{{width:{span},duration:{min(2.4, dur - 0.6):.2f},ease:"power2.inOut"}},{t0 + 0.2:.3f});')
        for i in range(n):
            at = t0 + 0.25 + min(2.4, dur - 0.6) * (i / max(1, n - 1))
            self.tw(f'tl.fromTo("#{sid}-p{i}",{{y:40,opacity:0}},{{y:0,opacity:1,duration:.45,ease:"back.out(1.6)"}},{at:.3f});')
            self.cue("click", at)
        self.drift(sid, t0, dur, 0.012)

    def _timeline_vertical(self, sid, t0, dur, pts, how):
        n = len(pts)
        top, span = 260, 820
        rows = "".join(f'<div id="{sid}-p{i}" style="position:absolute;left:150px;right:70px;top:{top + span * i / max(1, n - 1) - 34:.0f}px">'
                       f'<div style="position:absolute;left:-74px;top:22px;width:30px;height:30px;border-radius:50%;'
                       f'background:#E8C268;box-shadow:0 0 30px rgba(232,194,104,.7)"></div>'
                       f'<div style="font:900 60px/1 Poppins">{_e(p["when"])}</div>'
                       f'<div class="label" style="font-size:34px;margin-top:10px">{_e(p["what"])}</div></div>' for i, p in enumerate(pts))
        inner = (f'<div id="{sid}-line" style="position:absolute;left:89px;top:{top}px;width:4px;height:0;'
                 f'background:linear-gradient(#E8C268,rgba(232,194,104,.3))"></div>{rows}')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, how)
        run = min(2.4, dur - 0.6)
        self.tw(f'tl.to("#{sid}-line",{{height:{span},duration:{run:.2f},ease:"power2.inOut"}},{t0 + 0.2:.3f});')
        for i in range(n):
            at = t0 + 0.25 + run * (i / max(1, n - 1))
            self.tw(f'tl.fromTo("#{sid}-p{i}",{{x:40,opacity:0}},{{x:0,opacity:1,duration:.45,ease:"back.out(1.6)"}},{at:.3f});')
            self.cue("click", at)
        self.drift(sid, t0, dur, 0.012)

    def flow(self, t0, dur, data, how="wipe"):
        """How it works: nodes appear one by one, joined by arrows that draw themselves (vertical on a Short)."""
        sid = self._id("flow")
        nodes = [str(n) for n in data["nodes"]][:4]
        n = len(nodes)
        vertical = self.fmt == "short"
        # 2026-11-13 (point 5): long-video nodes were a thin band in an empty frame: taller, bigger words
        nw, nh = (760, 150) if vertical else (min(420, (self.w - 200) / n - 70), 280)
        gap = (self.h * 0.0 + 70) if vertical else 70
        total = n * nh + (n - 1) * gap if vertical else n * nw + (n - 1) * gap
        x0 = (self.w - (nw if vertical else total)) / 2
        y0 = self.cy - (total if vertical else nh) / 2
        html_, arrows = "", ""
        for i, text in enumerate(nodes):
            x = x0 if vertical else x0 + i * (nw + gap)
            y = y0 + i * (nh + gap) if vertical else y0
            gold = i == n - 1
            html_ += (f'<div class="card" id="{sid}-n{i}" style="position:absolute;left:{x:.0f}px;top:{y:.0f}px;width:{nw:.0f}px;'
                      f'height:{nh}px;display:flex;align-items:center;justify-content:center;text-align:center;padding:0 24px;'
                      f'border-color:{"rgba(232,194,104,.8)" if gold else "rgba(255,255,255,.12)"};'
                      f'box-shadow:0 20px 60px rgba(0,0,0,.6){",0 0 40px rgba(232,194,104,.35)" if gold else ""}">'
                      f'<div style="font:800 {54 if vertical else 58}px/1.12 Poppins;{"color:#E8C268" if gold else ""}">{_e(text)}</div></div>')
            if i < n - 1:
                if vertical:
                    ax, ay, aw, ah = x0 + nw / 2 - 4, y + nh + 8, 8, gap - 16
                else:
                    ax, ay, aw, ah = x + nw + 8, y0 + nh / 2 - 4, gap - 16, 8
                arrows += (f'<div id="{sid}-a{i}" style="position:absolute;left:{ax:.0f}px;top:{ay:.0f}px;width:{aw:.0f}px;'
                           f'height:{ah:.0f}px;background:#E8C268;border-radius:4px;transform-origin:{"50% 0" if vertical else "0 50%"}"></div>')
        self.scene(sid, t0, dur, arrows + html_)
        step = min(0.6, max(0.25, (dur - 0.5) / max(1, n)))
        for i in range(n):
            at = t0 + 0.1 + i * step
            self.tw(f'tl.fromTo("#{sid}-n{i}",{{scale:.6,opacity:0}},{{scale:1,opacity:1,duration:.35,ease:"back.out(1.8)"}},{at:.3f});')
            self.cue("pop", at)
            if i < n - 1:
                prop = "scaleY" if vertical else "scaleX"
                self.tw(f'tl.fromTo("#{sid}-a{i}",{{{prop}:0}},{{{prop}:1,duration:{step * 0.8:.2f},ease:"power2.out"}},{at + 0.25:.3f});')
        self.drift(sid, t0, dur, 0.01)

    def _dock_face(self, t):
        """A dock tile's face: the rendered logo tile, or for a kind of thing its icon on a glossy tile (owner
        2026-11-27), in the brand's colour when it has one."""
        if t.get("image"):
            return f'<img src="{self.asset(t["image"])}">'
        svg = t["svg"]
        fill = ' fill="currentColor"' if 'role="img"' in svg else ""
        svg = svg.replace("<svg ", f'<svg width="100%" height="100%"{fill} ', 1)
        return (f'<div style="width:100%;height:100%;border-radius:36px;display:grid;place-items:center;'
                f'background:linear-gradient(160deg,#2A3350,#0F1424);box-shadow:inset 0 2px 0 rgba(255,255,255,.18),'
                f'0 18px 40px rgba(0,0,0,.5);color:{t.get("color") or "#E8C268"}"><div style="width:58%;height:58%">{svg}</div></div>')

    def logo_dock(self, t0, dur, data):
        """Owner 2026-11-25 (Outskill's logo dock): a glass dock with a slot per tool; each real logo drops into its
        slot on the word that names it, its name under it, the slot flashing gold."""
        sid = self._id("dock")
        tiles = data["tiles"]
        n = len(tiles)
        long = self.fmt == "long"
        ts = (210 if long else 170) if n <= 4 else (190 if long else 140)
        gap = ts + (60 if long else 34)
        dw = gap * n + 40
        span = self.w            # the zone (Goli's quarter) scales the whole scene already
        dx = (span - dw) / 2
        if self.zone and long:
            # owner 2026-12-01 (a dock sat off to the right with the left of the screen empty): the zone scales from
            # the left edge, and a legibility boost pushed the dock toward Goli; its centre is placed so that, once
            # scaled, it sits in the middle of the space left of Goli
            k = 0.84 * getattr(self, "_boost", 1.0)
            dx = 0.02 * self.w + (0.39 * self.w - 0.02 * self.w) / k - dw / 2
        dy = self.cy - ts / 2 - 40
        slots = ""
        for i, t in enumerate(tiles):
            x = 20 + gap * i + (gap - ts) / 2
            slots += (f'<div id="{sid}-s{i}" style="position:absolute;left:{x:.0f}px;top:30px;width:{ts}px;height:{ts}px;'
                      f'border-radius:36px;border:3px dashed rgba(232,194,104,.35)"></div>'
                      f'<div class="tile" id="{sid}-t{i}" style="left:{x:.0f}px;top:30px;width:{ts}px;height:{ts}px;opacity:0">'
                      + self._dock_face(t)
                      + '</div>'
                      f'<div id="{sid}-l{i}" style="position:absolute;left:{x - 30:.0f}px;width:{ts + 60}px;top:{ts + 50}px;'
                      f'text-align:center;font:800 {34 if long else 30}px Poppins;color:#fff;opacity:0;white-space:nowrap;'
                      f'overflow:hidden;text-overflow:ellipsis">{_e(t.get("name", ""))}</div>')
        inner = (f'<div id="{sid}-d" style="position:absolute;left:{dx:.0f}px;top:{dy:.0f}px;width:{dw:.0f}px;height:{ts + 120}px;'
                 f'border-radius:48px;background:rgba(255,255,255,.05);border:2px solid #F2C14E;'
                 f'box-shadow:0 30px 80px rgba(0,0,0,.6),0 0 10px rgba(242,193,78,.9),0 0 26px rgba(242,193,78,.45)">{slots}</div>')
        if data.get("caption"):
            inner += (f'<div class="title" style="position:absolute;left:0;width:{span:.0f}px;top:{dy - 130:.0f}px;'
                      f'text-align:center;font-size:{64 if long else 72}px">{_e(data["caption"])}</div>')
        self.scene(sid, t0, dur, inner)
        self.tw(f'tl.fromTo("#{sid}-d",{{y:80,opacity:0}},{{y:0,opacity:1,duration:.45,ease:"power3.out"}},{t0:.3f});')
        self.cue("whoosh", t0)
        for i, t in enumerate(tiles):
            at = t0 + float(t.get("at", 0.3 + 0.5 * i))
            self.tw(f'tl.fromTo("#{sid}-t{i}",{{y:-160,scale:.5,rotation:-12,opacity:0}},{{y:0,scale:1,rotation:0,opacity:1,'
                    f'duration:.5,ease:"back.out(1.7)"}},{at:.3f});')
            self.tw(f'tl.fromTo("#{sid}-s{i}",{{borderColor:"rgba(232,194,104,1)",boxShadow:"0 0 40px rgba(232,194,104,.8)"}},'
                    f'{{borderColor:"rgba(232,194,104,0)",boxShadow:"0 0 0 rgba(0,0,0,0)",duration:.6,immediateRender:false}},{at + 0.35:.3f});')
            self.tw(f'tl.fromTo("#{sid}-l{i}",{{y:16,opacity:0}},{{y:0,opacity:1,duration:.3}},{at + 0.2:.3f});')
            self.cue("click", at + 0.35)

    def logo_tiles(self, t0, dur, data, how="rise"):
        """The real 3D logo tiles (rendered by vector.thumb_styles) float in with parallax."""
        if data.get("dock"):
            return self.logo_dock(t0, dur, data)
        sid = self._id("logos")
        tiles = data["tiles"]                               # [{"image": path}]
        n = len(tiles)
        gap = min(360, (self.w - 60) / max(1, n))
        ts = min(300, gap - 30) if not data.get("big") else (560 if self.fmt == "short" else 480)
        x0 = self.w / 2 - gap * (n - 1) / 2
        inner = "".join(f'<div class="tile" id="{sid}-t{i}" style="left:{x0 + gap * i - ts / 2:.0f}px;top:{self.cy - (ts / 2 + 70 if data.get("big") else 190):.0f}px;'
                        f'width:{ts:.0f}px;height:{ts:.0f}px">'
                        f'<img src="{self.asset(t["image"])}"></div>' for i, t in enumerate(tiles))
        if data.get("caption"):
            inner += (f'<div class="title" style="position:absolute;left:0;right:0;top:{self.cy + (ts / 2 - 30 if data.get("big") else 170):.0f}px;'
                      f'text-align:center;font-size:84px">{_e(data["caption"])}</div>')
        self.scene(sid, t0, dur, inner)
        for i in range(n):
            at = t0 + 0.12 * i
            self.tw(f'tl.fromTo("#{sid}-t{i}",{{y:220,rotation:{-14 + 9 * i},scale:.6,opacity:0}},{{y:0,rotation:{-6 + 4 * i},'
                    f'scale:1,opacity:1,duration:.8,ease:"back.out(1.5)"}},{at:.3f});')
            self.tw(f'tl.to("#{sid}-t{i}",{{y:{-18 - 8 * i},duration:{dur:.2f},ease:"sine.inOut"}},{at + 0.8:.3f});')
        self.cue("whoosh", t0)

    def follow_cta(self, t0, dur, data, how="rise"):
        sid = self._id("follow")
        fw = 960 if self.fmt == "short" else 900
        inner = (f'<div class="card" id="{sid}-c" style="position:absolute;left:50%;top:{self.cy}px;width:{fw}px;margin-left:-{fw // 2}px;'
                 f'transform:translateY(-50%);padding:60px;text-align:center">'
                 f'<div style="margin:0 auto 26px;width:150px;height:150px"><svg viewBox="-32 -32 64 64" width="150" height="150">{logo_mark(0, 0, 60, "#F4F1EA")}</svg></div>'
                 f'<div class="title" style="font-size:{104 if self.fmt == "short" else 86}px">Follow <span class="gold">GOLIDE</span></div>'
                 f'<div class="label" style="margin-top:20px;font-size:{40 if self.fmt == "short" else 34}px">{_e(data.get("reason", ""))}</div></div>')
        self.scene(sid, t0, dur, inner)
        self.entrance(sid, t0, "rise")
        self.cue("click", t0 + 0.4)

    def bookends(self, sid, t0, dur, intro, outro, x, y, w, size) -> None:
        """2026-11-12 (owner): long videos never open or close the same way. Seven openings, five endings,
        all on Goli and his set; the editor picks one of each per video (never the last few used)."""
        ch, end = f"#{sid}-ch", t0 + dur

        def walk(start, frm, to, secs):          # a walk: across, with a step bob and a sway
            self.tw(f'tl.fromTo("{ch}",{{x:{frm}}},{{x:{to},duration:{secs:.2f},ease:"power1.inOut",immediateRender:{str(start <= t0).lower()}}},{start:.3f});')
            steps = max(2, int(secs / .32))
            self.tw(f'tl.fromTo("{ch}",{{y:0,rotation:-2}},{{y:-18,rotation:2,duration:.16,ease:"sine.inOut",yoyo:true,'
                    f'repeat:{2 * steps - 1},immediateRender:false}},{start:.3f});')
            self.tw(f'tl.set("{ch}",{{y:0,rotation:0}},{start + secs:.3f});')

        if intro == "walk_in":
            walk(t0, -(x + w + 60), 0, 1.6)
        elif intro == "pop_up":
            self.tw(f'tl.fromTo("{ch}",{{y:{size * .75:.0f}}},{{y:0,duration:.55,ease:"back.out(2.2)"}},{t0 + .25:.3f});')
            self.cue("pop", t0 + .3)
        elif intro == "chair_spin":
            self.tw(f'tl.fromTo("{ch}",{{rotationY:-88,transformPerspective:1600,transformOrigin:"50% 60%"}},'
                    f'{{rotationY:0,duration:.75,ease:"back.out(1.6)"}},{t0 + .45:.3f});')
            self.cue("whoosh", t0 + .4)
        elif intro == "close_pull":
            ox, oy = x + w / 2, y + size * .3
            self.tw(f'tl.fromTo("#{sid} .cam",{{scale:2.4,transformOrigin:"{ox:.0f}px {oy:.0f}px"}},'
                    f'{{scale:1,duration:2.2,ease:"power3.inOut"}},{t0 + .5:.3f});')
        elif intro == "screen_on":
            self.tw(f'tl.fromTo("#{sid}-wall",{{opacity:.12}},{{opacity:1,duration:.25,ease:"power2.out"}},{t0 + .9:.3f});')
            self.tw(f'tl.fromTo("#{sid}-scr",{{opacity:0,scale:1.15}},{{opacity:1,scale:1,duration:.4,ease:"back.out(2)"}},{t0 + 1.0:.3f});')
            self.cue("click", t0 + .85)
        elif intro == "coffee":
            self.tw(f'tl.fromTo("{ch}",{{rotation:4,transformOrigin:"50% 90%"}},{{rotation:0,duration:.4,ease:"back.out(2)"}},{t0 + 1.0:.3f});')
        elif intro == "stage_slam":
            self.tw(f'tl.fromTo("#{sid} .title",{{scale:2.6,opacity:0}},{{scale:1,opacity:1,duration:.32,ease:"power4.in"}},{t0 + .35:.3f});')
            self.tw(f'tl.fromTo("#{sid} .cam",{{x:-14}},{{x:0,duration:.35,ease:"elastic.out(1,.3)"}},{t0 + .67:.3f});')
            self.cue("impact", t0 + .67)

        if outro == "wave_walk":
            walk(end - 1.5, 0, -(x + w + 60), 1.4)
        elif outro == "lights_off":
            self.tw(f'tl.to("#{sid}-wall",{{opacity:.1,duration:.15}},{end - 1.6:.3f});')
            self.tw(f'tl.to("#{sid}-dim",{{opacity:.92,duration:1.0,ease:"power2.in"}},{end - 1.2:.3f});')
            self.cue("click", end - 1.6)
        elif outro == "lean_back":
            self.tw(f'tl.to("{ch}",{{rotation:-7,y:18,transformOrigin:"50% 95%",duration:.6,ease:"power2.out"}},{end - 2.2:.3f});')
        elif outro == "chair_spin_away":
            self.tw(f'tl.to("{ch}",{{rotationY:88,transformPerspective:1600,transformOrigin:"50% 60%",duration:.6,ease:"back.in(1.6)"}},'
                    f'{end - 1.0:.3f});')
            self.cue("whoosh", end - 0.9)
        if self._subscribe_sid == sid:
            self.tw(f'tl.fromTo("#{sid}-subw",{{y:60,opacity:0}},{{y:0,opacity:1,duration:.45,ease:"back.out(1.8)"}},{t0 + .25:.3f});')
            press = t0 + min(1.2, dur * .35)
            self.tw(f'tl.to("#{sid}-btn",{{scale:.9,duration:.08}},{press:.3f});')
            self.tw(f'tl.to("#{sid}-btn",{{scale:1,backgroundColor:"#3A3D48",duration:.18}},{press + .08:.3f});')
            self.tw(f'tl.to("#{sid}-s1",{{opacity:0,duration:.12}},{press + .08:.3f});')
            self.tw(f'tl.to("#{sid}-s2",{{opacity:1,duration:.12}},{press + .12:.3f});')
            self.tw(f'tl.fromTo("#{sid}-bell",{{rotation:0}},{{rotation:18,duration:.09,yoyo:true,repeat:7,ease:"sine.inOut"}},{press + .35:.3f});')
            self.tw(f'tl.set("#{sid}-bell",{{rotation:0}},{press + 1.1:.3f});')
            self.cue("click", press)
            self.cue("pop", press + .35)
        if outro == "end_card":
            self.tw(f'tl.fromTo("#{sid}-end",{{x:120,opacity:0}},{{x:0,opacity:1,duration:.5,ease:"back.out(1.6)"}},{t0 + .3:.3f});')
            self.tw(f'tl.fromTo("#{sid}-sub",{{scale:1}},{{scale:1.08,duration:.35,yoyo:true,repeat:5,ease:"sine.inOut"}},{t0 + 1.0:.3f});')

    LIVE_MOVES = {"point": "point_screen", "point_left": "point_screen", "explain": "explain", "think": "think",
                  "shrug": "shrug", "point_up": "point_up", "point_both_up": "both_up", "wave": "wave", "thumbs_up": "thumbs_up"}

    def _live_add(self, layer, t0, dur, data, moves, looks):
        """One live layer for the whole video (one 3D load, one WebGL canvas): each scene adds its stretch of the plan
        in video time; the layer shows only during its scenes."""
        L = self.live_layers.setdefault(layer, {"windows": [], "plan": {"seed": 17, "cues": [], "words": [], "moves": [],
                                                                         "looks": [], "talk": []}, "data": data})
        P = L["plan"]
        L["windows"].append((t0, dur))
        P["cues"] += [[t0 + float(c["start"]), c["value"]] for c in data.get("cues") or [] if float(c["start"]) < dur]
        P["cues"].append([t0 + dur, "X"])
        P["words"] += [[a, a + 0.2, w] for a, w in self.spoken if t0 <= a < t0 + dur]
        P["moves"] += [{"name": moves[q["pose"]], "at": t0 + float(q["at"])} for q in data.get("poses") or []
                       if not data.get("auto") and q.get("pose") in moves and 0 < float(q["at"]) < dur - 1.0][:3]
        P["looks"] += [dict(lk, at=t0 + lk["at"]) for lk in looks]
        P["talk"].append([t0, t0 + dur])
        if layer == "room":
            P.setdefault("tv", []).extend(self._tv_content(t0, dur, data))
            self._live_direct(P, t0, dur, data)
            self._live_storyboard(P, t0, dur, data)
        else:
            P["mug"] = False                            # standing: no mug to sip from
            P["stand"] = True                           # the presenter's own director (goli_live.js presenter)
            P["content"] = "side" if self.fmt == "long" else "above"

    ACTS = {"sip", "lean_back", "laugh", "nod_yes", "chin_rest", "swivel", "point_screen", "thumbs_up", "glasses_off",
            "lean_in", "type"}

    def _live_storyboard(self, P, t0, dur, data):
        """The storyboard's studio columns (owner 2026-11-26): the sentence's shot, cut on the sentence (a classic studio
        cut, never a drift inside it), and Goli's act as it starts: a move, the laptop lid shut or opened, or the walk to
        the big screen (at most once every 90 s)."""
        shot = data.get("shot")
        if shot in ("main", "close", "wide", "screen"):
            cams = P["camera"]
            if not cams or cams[-1].get("shot") != shot or cams[-1]["at"] > t0:
                cams.append({"at": t0, "shot": shot, "dur": 0.01})
        act = data.get("act")
        if not act or act == "none":
            return
        a = t0 + 0.25
        if act in self.ACTS:
            P["moves"] = [m for m in P["moves"] if not (a - 0.5 <= m["at"] <= a + 2.5)]
            P["moves"].append({"name": act, "at": a})
        elif act in ("lid_close", "lid_open"):
            closed = getattr(self, "_lid_closed", False)
            if (act == "lid_close") != closed:
                P["moves"].append({"name": "lid", "at": a})
                P["props"].append({"at": a + 0.55, "piece": "lid", "tilt": 102 if act == "lid_close" else -102, "dur": 0.6})
                self._lid_closed = act == "lid_close"
        elif act == "walk_screen" and t0 - getattr(self, "_last_walk", -999) >= 90:
            self._live_direct(P, t0, max(dur, 19.0), dict(data, screen=data.get("screen") or "tv"))

    def _live_direct(self, P, t0, dur, data):
        """The stage director (owner 2026-11-26: "he can get up, move the chair, walk, come back and sit"): in a long
        studio scene whose screen shows the real page, at most once every 90 s, Goli pushes back from the desk, rolls
        back, hops off, walks round to the screen, turns his back to point at it, comes back and sits. Free: no model
        call, from the scene's length and picture. The camera follows (wide, over his shoulder, back to the main shot)."""
        # (owner 2026-12-01, "phasing of chair": rolled back 0.45 m the chair's back went 0.3 m into the wall; the room
        # has 4 cm behind it, so he rolls back 4 cm and hops off sideways)
        X, Y, B = -0.574, -0.95, -0.91
        P.setdefault("path", [{"at": 0, "x": X, "y": Y, "face": 0}])
        P.setdefault("sit", [[0, 1]]); P.setdefault("props", []); P.setdefault("camera", [{"at": 0, "shot": "main"}])
        if not getattr(self, "_mic_pulled", False) and dur >= 4:   # the first studio scene: he pulls the mic in
            self._mic_pulled = True
            P["moves"].append({"name": "mic", "at": t0 + 0.4})
            P["props"].append({"at": t0 + 0.85, "piece": "mic", "dx": 0.07, "dy": -0.03, "turn": -14, "dur": 0.5})
        last = getattr(self, "_last_walk", -999)
        # (2026-12-01: his walk is filmed wide and over his shoulder, where a page cannot be read: only for a photo)
        if not data.get("screen") or data.get("screen_kind") == "page" or dur < 19 or t0 - last < 90:
            return
        self._last_walk = t0
        a = t0 + 1.5
        P["moves"] = [m for m in P["moves"] if not (a - 1 <= m["at"] <= a + 17)]
        P["moves"] += [{"name": "push_desk", "at": a}, {"name": "point_screen", "at": a + 7.1}, {"name": "explain", "at": a + 9.6},
                       {"name": "push_desk", "at": a + 15.0}]
        P["props"] += [{"at": a + 0.3, "piece": "chair", "dy": 0.04, "dur": 0.9}, {"at": a + 15.2, "piece": "chair", "dy": -0.04, "dur": 0.9}]
        P["sit"] += [[a + 1.3, 0], [a + 14.4, 1]]
        P["path"] += [{"at": a + 0.3, "x": X, "y": Y, "face": 0}, {"at": a + 1.2, "x": X, "y": B, "face": 0, "glide": True},
                      {"at": a + 2.2, "x": X, "y": B, "face": 0}, {"at": a + 4.1, "x": 1.05, "y": B, "face": 0},
                      {"at": a + 5.8, "x": 1.05, "y": -2.75, "face": 0}, {"at": a + 6.3, "x": 1.05, "y": -2.75, "face": 0},
                      {"at": a + 7.0, "x": 1.05, "y": -2.75, "face": 140}, {"at": a + 8.8, "x": 1.05, "y": -2.75, "face": 140},
                      {"at": a + 9.5, "x": 1.05, "y": -2.75, "face": 0}, {"at": a + 10.6, "x": 1.05, "y": -2.75, "face": 0},
                      {"at": a + 12.1, "x": 1.05, "y": B, "face": 0}, {"at": a + 14.0, "x": X, "y": B, "face": 0},
                      {"at": a + 15.2, "x": X, "y": B, "face": 0}, {"at": a + 16.1, "x": X, "y": Y, "face": 0, "glide": True}]
        if self.fmt == "short":
            # 9:16 (owner 2026-12-01, "the same flow as long form"): the TV hangs above his desk, so he walks out past
            # the desk's right end (x 0.9, clear of it), along its front and stops under the TV, his back to us
            P["path"] = [k for k in P["path"] if k["at"] < a + 0.3] + [
                {"at": a + 0.3, "x": X, "y": Y, "face": 0}, {"at": a + 1.2, "x": X, "y": B, "face": 0, "glide": True},
                {"at": a + 2.2, "x": X, "y": B, "face": 0}, {"at": a + 3.6, "x": 0.9, "y": B, "face": 0},
                {"at": a + 5.0, "x": 0.9, "y": -2.75, "face": 0}, {"at": a + 6.3, "x": -0.3, "y": -2.75, "face": 0},
                {"at": a + 7.0, "x": -0.3, "y": -2.75, "face": 180}, {"at": a + 8.8, "x": -0.3, "y": -2.75, "face": 180},
                {"at": a + 9.5, "x": -0.3, "y": -2.75, "face": 0}, {"at": a + 10.8, "x": 0.9, "y": -2.75, "face": 0},
                {"at": a + 12.1, "x": 0.9, "y": B, "face": 0}, {"at": a + 14.0, "x": X, "y": B, "face": 0},
                {"at": a + 15.2, "x": X, "y": B, "face": 0}, {"at": a + 16.1, "x": X, "y": Y, "face": 0, "glide": True}]
        # ReachMora's footsteps: one every 0.285 s while he walks (not while he glides on the chair)
        legs = sorted(P["path"], key=lambda k: k["at"])
        for k0, k1 in zip(legs, legs[1:]):
            if k1.get("glide") or (k0["x"], k0["y"]) == (k1["x"], k1["y"]) or k0["at"] < a:
                continue
            t = k0["at"] + 0.1
            while t < k1["at"]:
                self.sfx.append({"kind": "step", "t": round(t, 3)}); t += 0.285
        if self.fmt == "short":      # 9:16: told in cuts (out of the main shot, into the screen shot and back)
            P["camera"] += [{"at": a + 0.1, "shot": "main", "dur": 0.01}, {"at": a + 4.2, "shot": "screen", "dur": 0.01},
                            {"at": a + 10.6, "shot": "main", "dur": 0.01}]
        else:
            P["camera"] += [{"at": a + 0.6, "shot": "wide", "dur": 1.6}, {"at": a + 6.4, "shot": "screen", "dur": 1.2},
                            {"at": a + 9.3, "shot": "wide", "dur": 1.2}, {"at": a + 14.6, "shot": "main", "dur": 1.6}]
        P["looks"] += [{"at": a + 2.0, "target": "right"}, {"at": a + 5.6, "target": "camera"}, {"at": a + 6.8, "target": "screen"},
                       {"at": a + 9.4, "target": "camera"}]

    def _tv_content(self, t0, dur, data):
        """What the 3D TV shows through a studio scene (owner 2026-11-25: never black; 2026-11-27: no stalling): the
        real picture when the scene has one; otherwise each spoken sentence's own words as it is said (a long studio
        stretch changes with the talk), the key word lit. Drawn ON the 3D screen. Returns [[time, content], ...]."""
        from .editor import _no_dots
        if data.get("screen"):
            return [[t0, self.asset(data["screen"])]]
        out, cur, start = [], [], None
        spoken = [(a, w) for a, w in getattr(self, "spoken", []) if t0 - 0.05 <= a < t0 + dur]

        def flush():
            words = _headline([w for w in (_no_dots(x) for x in cur) if w.strip()])
            if words:
                at = t0 if not out else max(start - 0.1, t0)
                punch = str(data.get("punch") or "") if not out else ""
                if punch.lower().strip(".,!?") not in [w.lower().strip(".,!?") for w in words]:
                    punch = max(words, key=lambda w: len(w.strip(".,!?\"'")))
                out.append([round(at, 3), {"words": words, "punch": punch.lower().strip(".,!?\"'")}])

        first = [_no_dots(str(w.get("text", ""))) for w in data.get("words") or []]
        for a, w in spoken:
            if start is None:
                start = a
            cur.append(w)
            if w.rstrip().endswith((".", "?", "!")) or len(cur) >= 24:
                flush(); cur, start = [], None
        if cur:
            flush()
        if first and any(x.strip() for x in first):
            head = {"words": _headline([x for x in first if x.strip()]), "punch": str(data.get("punch") or max(first, key=len)).lower().strip(".,!?")}
            out = [[t0, head]] + [e for e in out if e[0] > t0 + 1.0]
        # owner 2026-12-01 ("objects rather than text on the TV"): a sentence that names a real thing (an app, a
        # model, a kind of work) shows that thing, its logo or icon on a glossy tile with its name, not the sentence
        named = str(data.get("named") or "")
        for e in out:
            if not isinstance(e[1], dict):
                continue
            thing = self._tv_thing(named if e is out[0] else "", e[1]["words"])
            if thing:
                e[1] = thing
        return out or [[t0, None]]

    def _tv_thing(self, named, words):
        """The thing a TV sentence names, as {"icon", "color", "name"}: the plan row's named thing first, else the
        sentence's own words (two-word names before single words, longest first); None when nothing is a real thing."""
        import json as _json
        from . import thing_icons
        tries = [named] if named else []
        clean = [w.strip(".,!?\"'():;").strip() for w in words]
        # only names: a capitalised word that does not start the sentence, a two-word name made of them, or a plain
        # kind of thing the icon set knows ("dashboard"); never an ordinary word that happens to be a company's name
        proper = [i for i, w in enumerate(clean) if i > 0 and w[:1].isupper()]
        tries += [clean[i] + " " + clean[i + 1] for i in proper if i + 1 < len(clean) and clean[i + 1][:1].isupper()]
        tries += sorted((clean[i] for i in proper), key=len, reverse=True)
        tries += [w for w in clean if w.lower() in thing_icons.KINDS]
        for t in tries:
            if not t:
                continue
            pic = _json.loads(thing_icons.picture(t) or "null")
            if pic and pic.get("svg"):
                return {"icon": pic["svg"], "color": pic.get("color") or "#E8C268", "name": t[:28]}
        return None

    def live_host(self, sid, t0, dur, data):
        """The studio scene played live (owner 2026-11-26, assets/edit/g3d/studio_live.js): the 3D room with its
        baked light, Goli seated and talking, his gestures from the words, eyes on the camera and on the screen when it
        shows a picture. The screen's picture or words stay on top as before (the main camera keeps the screen where
        the plates had it)."""
        self.uses_three = True
        self.uses_live = True
        looks = [{"at": 0, "target": "camera"}] + ([{"at": 0.6, "target": "screen"}, {"at": 1.8, "target": "camera"}]
                                                   if data.get("screen") else [])
        self._live_add("room", t0, dur, data, self.LIVE_MOVES, looks)
        # the screen's picture or words are drawn ON the 3D TV (_tv_content, 2026-11-27), right in every camera shot
        self.tw(f'tl.to("#brand .logo",{{opacity:0,duration:.2}},{t0:.3f});tl.to("#brand .logo",{{opacity:.92,duration:.3}},{t0 + dur:.3f});')
        self.cue("pop", t0 + 0.1)

    def live_standing(self, sid, t0, dur, data, x, y, w, size):
        """Goli standing beside or under the proof, live (owner 2026-11-26): the rigged Goli in his sprites' own box and
        camera, so the layout stays as it is; he talks with his hands from the words and looks at the proof above."""
        self.uses_three = True
        self.uses_live = True
        moves = dict(self.LIVE_MOVES, point="point_up", point_left="point_up")
        self._live_add("stand", t0, dur, data, moves,
                       [{"at": 0, "target": "camera"}, {"at": 1.2, "target": "content"}, {"at": 2.4, "target": "camera"}])
        if self.light:                              # on the light stage a soft shadow under his feet is his floor
            self.parts.append(f'<section id="{sid}-fl" class="scene clip" data-start="{t0:.3f}" data-duration="{dur:.3f}" style="z-index:38">'
                              f'<div class="stage"><div class="cam"><div style="position:absolute;left:{x + w * .14:.0f}px;top:{y + size * .838:.0f}px;'
                              f'width:{w * .72:.0f}px;height:{size * .07:.0f}px;background:radial-gradient(closest-side,rgba(24,44,84,.34),'
                              f'rgba(24,44,84,.12) 60%,transparent)"></div></div></div></section>')
        self.live_layers["stand"]["box"] = (x, y, w, size)
        self.parts.append(f'<section id="{sid}" class="scene clip" data-start="{t0:.3f}" data-duration="{dur:.3f}" style="z-index:40">'
                          f'<div class="stage"><div class="cam"><div id="{sid}-ch" data-box="goli" style="position:absolute;'
                          f'left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{size}px"></div></div></div></section>')
        self.cue("pop", t0 + 0.1)

    def live_layers_html(self, duration):
        """The live layers, one per kind, spanning the video; shown only in their scenes' windows."""
        from ..goli3d import kits, video as goli3d
        html = ""

        def merge(wins):
            out = []
            for a, d in sorted(wins):
                if out and a <= out[-1][0] + out[-1][1] + 0.05:
                    out[-1] = (out[-1][0], max(out[-1][0] + out[-1][1], a + d) - out[-1][0])
                else:
                    out.append((a, d))
            return out

        # owner 2026-11-27 ("I saw him in two forms... he can only show as one"): while the studio is on screen, no other
        # Goli: the standing one and every Goli beside a block step out for the studio's windows
        room_w = merge(getattr(self, "live_layers", {}).get("room", {}).get("windows", []))
        for hsid, h0, hd in getattr(self, "side_hosts", []):
            for a, d in room_w:
                lo, hi = max(a, h0), min(a + d, h0 + hd)
                if hi - lo > 0.04:
                    self.tw(f'tl.set("#{hsid}",{{autoAlpha:0}},{lo:.3f});')
                    if hi < h0 + hd - 0.04:
                        self.tw(f'tl.set("#{hsid}",{{autoAlpha:1}},{hi:.3f});')
        if room_w and "stand" in getattr(self, "live_layers", {}):
            cut = []
            for a, d in self.live_layers["stand"]["windows"]:
                segs = [(a, a + d)]
                for ra, rd in room_w:
                    segs = [p for x0, x1 in segs for p in ((x0, min(x1, ra)), (max(x0, ra + rd), x1)) if p[1] - p[0] > 0.04]
                cut += [(x0, x1 - x0) for x0, x1 in segs]
            self.live_layers["stand"]["windows"] = cut
        for layer, L in getattr(self, "live_layers", {}).items():
            lid = f"live-{layer}"
            kit = L["data"].get("outfit") or getattr(self, "outfit", None) or "royal"
            plan = dict(L["plan"], duration=duration)
            if layer == "room":
                plan.setdefault("sit", [[0, 1]])
                canvas = (f'<canvas id="{lid}" width="{self.w}" height="{self.h}" style="position:absolute;left:0;top:0;'
                          f'width:{self.w}px;height:{self.h}px"></canvas>')
                js = (f'const go = (m) => m.mountStudio('
                      f'document.getElementById("{lid}"), {{base: "./goli3d", kit: {json.dumps(kit)}, '
                      f'glasses: {json.dumps(kits.glasses(kit))}, plan: {json.dumps(plan)}}});const p = import("./three/g3d/studio_live.js").then(go);')
                z = 1
            else:
                x, y, w, size = L["box"]
                fx0, fy0, fx1, fy1 = goli3d.frame()      # the sprites' crop of the 1000 x 1100 render
                k = size / (fy1 - fy0)
                mirror = self.fmt == "long"
                canvas = (f'<canvas id="{lid}" width="{round(1000 * k)}" height="{round(1100 * k)}" style="position:absolute;left:{x - fx0 * k:.0f}px;'
                          f'top:{y - fy0 * k:.0f}px;width:{1000 * k:.0f}px;height:{1100 * k:.0f}px;'
                          f'{"transform:scaleX(-1);" if mirror else ""}"></canvas>')
                js = (f'const go = (m) => m.mount('
                      f'document.getElementById("{lid}"), {{base: "./goli3d", kit: {json.dumps(kit)}, '
                      f'glasses: {json.dumps(kits.glasses(kit))}, plan: {json.dumps(plan)}}});const p = import("./three/g3d/goli_live.js").then(go);')
                z = 39
            titles = (f'<div id="{lid}-ov" style="position:absolute;inset:0">' + "".join(
                f'<div id="{tsid}-t" style="position:absolute;inset:0;visibility:hidden">{t}</div>'
                for tsid, a, d, t in L.get("titles", [])) + '</div>')
            for tsid, a, d, _ in L.get("titles", []):
                self.tw(f'tl.set("#{tsid}-t",{{visibility:"visible"}},{a:.3f});tl.set("#{tsid}-t",{{visibility:"hidden"}},{a + d:.3f});')
            html += (f'<section id="{lid}-s" class="scene clip" data-start="0" data-duration="{duration:.3f}" style="z-index:{z}">'
                     f'<div class="stage"><div class="cam">{canvas}{titles}</div></div><script type="module">window.__g3d = window.__g3d || {{}}; window.__liveWaits = window.__liveWaits || [];'
                     # (2026-11-27: a first draw at load was tried for the opening second; it made the page load past
                     # HyperFrames' 45 s readiness limit on the filming machines, two spans failed every try: removed)
                     # a filming machine (remote.film_part writes window.__span) loads only the 3D its span shows
                     f'const W = {json.dumps([[round(a, 2), round(a + d, 2)] for a, d in merge(L["windows"])])}, sp = window.__span;'
                     f'if (!sp || W.some((w) => sp[1] + 0.5 > w[0] && w[1] > sp[0] - 0.5)) {{ {js} '
                     f'window.__liveWaits.push(p.then((f) => {{ window.__g3d["{lid}"] = f; }})); }}</script></section>')
            # drawn on the video's own clock; hidden outside its scenes
            merged = merge(L["windows"])
            # drawn only inside its scenes (outside them the 3D is not drawn at all: speed)
            win = json.dumps([[round(a, 3), round(a + d, 3)] for a, d in merged])
            self.tw(f'(function(){{var W={win};var o={{s:0}};tl.fromTo(o,{{s:0}},{{s:{duration:.3f},duration:{duration:.3f},ease:"none",onUpdate:function(){{'
                    f'var f=window.__g3d&&window.__g3d["{lid}"];if(!f)return;var t=o.s,on=false;for(var i=0;i<W.length;i++)if(t>=W[i][0]-0.05&&t<W[i][1]+0.05)on=true;'
                    f'if(!on)return;__g3dLater("{lid}",function(){{f(t);var ov=document.getElementById("{lid}-ov");'
                    f'if(ov&&f.mainShot)ov.style.opacity=f.mainShot(t)?1:0;}});}}}},0);}})();')
            self.tw(f'tl.set("#{lid}",{{autoAlpha:0}},0);')
            for t0, dur in merged:
                self.tw(f'tl.set("#{lid}",{{autoAlpha:1}},{t0:.3f});tl.set("#{lid}",{{autoAlpha:0}},{t0 + dur:.3f});')
        return html

    def host(self, t0, dur, data, how="rise"):
        """Pango, the GOLIDE host, talking with the owner's voice. place: full (left half, the scene's
        words on the right), left/right (standing beside another scene), corner (small bubble over a
        screenshot). Poses change on words; the mouth follows Rhubarb cues; he blinks and breathes."""
        from . import mascot

        sid = self._id("host")
        place = data.get("place", "full")
        if place == "studio" and getattr(self, "live", False):
            return self.live_host(sid, t0, dur, data)
        if place != "studio":
            # owner 2026-11-27 ("he can only show as one"): a Goli beside a block steps out while the studio is on screen
            self.side_hosts = getattr(self, "side_hosts", []) + [(sid, t0, dur)]
        self.uses_mascot = True
        poses = data.get("poses") or [{"pose": "talk", "at": 0}]
        cues = data.get("cues") or []
        outfit = data.get("outfit") or self.outfit
        self.outfits.add(outfit)
        # 2026-11-12 (owner): big enough to be seen; 2026-11-13 (review): at 820 he took 30% of the frame and
        # pushed the proof small, so 700 beside a larger proof area
        side = 640 if self.fmt == "short" else 700
        # "beside": next to a finished video's panel (Stickman + Goli, 2026-11-17): full body so his arms read
        beside = 600 if self.fmt == "long" else 680     # 2026-11-17: 800 looked huge on long; 2026-11-21: 600 keeps his point 30 px off the panel
        size = {"full": 1000, "left": 860, "right": 860, "corner": 420, "studio": studio.layout(self.fmt)["size"],
                "lower": studio.layout("lower")["size"], "side": side, "beside": beside}[place]
        from ..goli3d import video as goli3d

        goli3d.require()                 # 2026-11-21 (owner): the real 3D Goli only; no flat fallback, a gap stops the run
        live_stand = place == "side" and getattr(self, "live_side", False)
        # one live Goli, one place: on a long video he stands whole beside every block (2026-12-24)
        stands = (bool(data.get("stands")) or live_stand) and self.fmt == "long"
        if stands:          # 2026-12-22 (approved from stills): beside a written scene he stands whole, feet in the frame
            size = 600
        w = size * goli3d.aspect()
        x = {"full": self.w * 0.27 - w / 2, "left": 40, "right": self.w - w - 40, "corner": self.w - w - 50,
             "studio": studio.layout(self.fmt)["seat_x"] - w / 2, "lower": studio.layout("lower")["seat_x"] - w / 2,
             "side": (self.w - w) / 2 if self.fmt == "short" else self.w - w + 60,
             "beside": -10 if self.fmt == "short" else self.w - w + 40}[place]
        y = self.h - size - (30 if place != "corner" else 20)
        if place == "side":   # standing beside the block; on a Short his feet stay above YouTube's caption area
            # long: knees at the frame's bottom edge; Short (owner 2026-11-25): under the proof and the captions, his
            # feet low behind YouTube's own buttons
            # owner 2026-11-25 ("captions collided with Goli"): his head starts under the caption band
            y = (max(1840, layout.SHORT_CAP_BOTTOM + 35 + size) if self.fmt == "short" else self.h + 150) - size
        if place == "beside":     # long: feet just under the frame's edge; Short: feet above YouTube's caption area
            y = (1700 if self.fmt == "short" else self.h + 30) - size
        if stands:
            x, y = 1640 - w / 2, self.h - 6 - size
        if place in ("studio", "lower"):      # seated: desk top at his waist
            y = studio.layout(self.fmt if place == "studio" else "lower")["desk_y"] - goli3d.waist(size)
        if live_stand:
            return self.live_standing(sid, t0, dur, data, x, y, w, size)
        # 2026-11-13 (owner): Goli gestures TOWARD what he talks about. His poses point to screen right; standing on
        # the right of a long video (the content on his left) he is mirrored, so a point, a thumbs up or a look goes
        # to the content and never off the frame edge. A pose that would point away from the content is turned round.
        mirror = self.fmt == "long" and place in ("side", "corner", "right", "beside")
        if self.fmt == "long":
            poses = [dict(p, pose="point") if p.get("pose") == "point_left" else p for p in poses]
        flip = "transform:scaleX(-1);" if mirror else ""
        layers = ""
        for k, p in enumerate(poses):
            uid = f"{sid}-p{k}"
            layers += (f'<div id="{uid}" class="{sid}-pose" style="position:absolute;left:0;top:0;width:{w:.0f}px;'
                       f'height:{size}px;opacity:{1 if k == 0 else 0}">'
                       f'{goli3d.layer(p["pose"], uid, outfit, size, self.asset)}</div>')
        bubble = ""
        if place == "studio":
            self.uses_studio = True
            bubble = studio.back(sid, self.fmt, self.asset)
        elif place == "lower":
            self.uses_studio = True
            bubble = studio.lower_back(sid, self.asset)
        elif place != "corner":     # open stage: back-wall wordmark, spotlight, floor grid to the horizon, glow disc
            # the end card or the subscribe button owns the right side: no floating panels
            end_card = data.get("outro") == "end_card" or bool(data.get("subscribe"))
            cxp = x + w / 2
            panels = "".join(
                f'<div class="panel" id="{sid}-pn{i}" style="left:{px:.0f}px;top:{py:.0f}px;width:{pw}px;height:{ph_}px">{body}</div>'
                for i, (px, py, pw, ph_, body) in enumerate([] if end_card else [
                    (max(40, cxp - w * .95), self.h * .2, 190, 130,
                     '<div style="display:flex;gap:12px;align-items:flex-end;height:100%;padding:0 26px 22px">'
                     + "".join(f'<div style="width:22px;height:{hb}px;border-radius:6px;background:{c}"></div>'
                               for hb, c in ((30, "#2450E6"), (52, "#4C7DFF"), (78, "#E8C268"), (64, "#4C7DFF")))
                     + '</div>'),
                    (min(self.w * .46, cxp + w * .62), self.h * .12, 170, 110,
                     '<div style="font:900 52px/110px Poppins;color:#E8C268;text-align:center">&lt;/&gt;</div>'),
                ]))
            dots = "".join(f'<div class="dotp" id="{sid}-d{i}" style="left:{dx_:.0f}px;top:{dy_:.0f}px;opacity:{op}"></div>'
                           for i, (dx_, dy_, op) in enumerate([(cxp - 320, 300, .7), (cxp + 300, 380, .5), (cxp - 180, 180, .4),
                                                               (cxp + 420, 220, .6), (cxp - 420, 520, .5)]))
            bubble = (f'<div class="studio" id="{sid}-set"><div class="wall">GOLIDE</div>'
                      f'<div class="spot" style="left:{cxp - 450:.0f}px"></div><div class="horizon"></div><div class="floor"></div>'
                      f'{panels}{dots}'
                      f'<div class="disc" style="left:{cxp - w * .62:.0f}px;top:{y + size * .9:.0f}px;width:{w * 1.24:.0f}px;'
                      f'height:{size * .13:.0f}px"></div></div>')
        if stands:          # on the light stage his own soft shadow is his floor; it fades before the picture's edge
            bubble = ""
            fade = "linear-gradient(90deg,transparent 0%,#000 16%,#000 84%,transparent 100%)"
            flip += f"-webkit-mask-image:{fade};mask-image:{fade};"
        elif place in ("side", "beside"):
            bubble = (f'<div class="disc" style="left:{x + w * .12:.0f}px;top:{y + size * .93:.0f}px;width:{w * .76:.0f}px;'
                      f'height:{size * .09:.0f}px"></div>')
        if place == "corner":
            bubble = (f'<div data-box="goli" class="card" id="{sid}-bub" style="position:absolute;left:{x - 24:.0f}px;top:{y + size * .14:.0f}px;'
                      f'width:{w + 48:.0f}px;height:{size * .88:.0f}px;border-radius:36px;background:radial-gradient('
                      f'circle at 50% 35%,#1E3A9E,#0B0F1E 75%);border:2px solid rgba(232,194,104,.55)"></div>')
        title = ""
        if place in ("full", "studio") and data.get("words") and data.get("outro") != "end_card" and not data.get("subscribe"):
            spans = "".join(f'<span class="word{" gold" if w_["text"].lower().strip(".,!?") == str(data.get("punch", "")).lower() else ""}" '
                            f'id="{sid}-w{i}">{_e(w_["text"])}</span>' for i, w_ in enumerate(data["words"]))
            if place == "studio":       # the words appear on the studio's screen, filling it (owner 2026-11-25)
                x0, y0, x1, y1 = studio.screen_rect(self.fmt)
                wf = 92 if self.fmt == "short" else 84
                title = (f'<div id="{sid}-scr" style="position:absolute;left:{x0 + 60:.0f}px;width:{x1 - x0 - 120:.0f}px;'
                         f'top:{y0:.0f}px;height:{y1 - y0:.0f}px;display:flex;align-items:center">'
                         f'<div class="title" style="font-size:{wf}px;line-height:1.05">{spans}</div></div>')
            else:
                title = (f'<div style="position:absolute;left:{self.w * 0.52:.0f}px;right:110px;top:50%;margin-top:-170px">'
                         f'<div class="title" style="font-size:96px">{spans}</div></div>')
        if place == "studio" and data.get("screen") and not title:
            # 2026-11-20 (owner): the video wall shows a real picture of the story, never an empty wall or headline
            # owner 2026-11-25: the picture fills the boardroom screen (a slim margin, so LIVE and the mark stay)
            x0, y0, x1, y1 = studio.screen_rect(self.fmt)
            src = self.asset(data["screen"])
            title = (f'<div id="{sid}-scr" style="position:absolute;left:{x0 + 22:.0f}px;width:{x1 - x0 - 44:.0f}px;top:{y0 + 56:.0f}px;'
                     f'height:{y1 - y0 - 100:.0f}px;border-radius:10px;overflow:hidden">'
                     f'<img src="{src}" style="width:100%;height:100%;object-fit:cover;object-position:50% 0"></div>')
        front = (studio.front(sid, self.fmt, self.asset) if place == "studio" else studio.front(sid, "lower", self.asset)
                 if place == "lower" else "")
        floor = (studio.layout(self.fmt)["desk_y"] if place == "studio" else studio.layout("lower")["desk_y"]
                 if place == "lower" else "")
        intro, outro = data.get("intro"), data.get("outro")
        self._subscribe_sid = sid if data.get("subscribe") else None
        card = ""
        if outro == "end_card":       # our own end card (owner 2026-11-12): Goli points at it
            card = (f'<div class="card" data-box="card" id="{sid}-end" style="position:absolute;left:{self.w * .5:.0f}px;top:{self.h * .2:.0f}px;'
                    f'width:{self.w * .42:.0f}px;padding:56px 60px;text-align:center;border:2px solid rgba(232,194,104,.6)">'
                    f'<svg viewBox="-32 -32 64 64" width="120" height="120">{mascot.logo_mark(0, 0, 60, "#F4F1EA")}</svg>'
                    f'<div class="title" style="font-size:64px;margin:18px 0 26px">More every day</div>'
                    f'<div id="{sid}-sub" style="display:inline-block;background:#E8C268;color:#0B0D12;font:900 46px/1 Poppins;'
                    f'padding:24px 52px;border-radius:60px">Subscribe</div>'
                    f'<div class="label" style="margin-top:30px;font-size:38px;color:#F4F1EA">golidee.com</div></div>')
        if data.get("subscribe"):     # 2026-11-12 (owner): Goli points at the Subscribe button; it is pressed; the bell rings
            bx, by = (self.w * .52, self.h * .36) if self.fmt == "long" else (self.w * .5 - 330, 470)
            card += (f'<div id="{sid}-subw" data-box="card" style="position:absolute;left:{bx:.0f}px;top:{by:.0f}px;display:flex;'
                     f'align-items:center;gap:34px;padding:34px 40px;border-radius:40px;background:rgba(18,20,30,.92);'
                     f'border:2px solid rgba(255,255,255,.14);box-shadow:0 30px 70px rgba(0,0,0,.5)">'
                     f'<svg viewBox="-32 -32 64 64" width="96" height="96">{mascot.logo_mark(0, 0, 60, "#F4F1EA")}</svg>'
                     f'<div id="{sid}-btn" style="position:relative;width:400px;text-align:center;background:#E53935;color:#fff;'
                     f'font:900 52px/1 Poppins;padding:30px 0;border-radius:60px;white-space:nowrap">'
                     f'<span id="{sid}-s1">Subscribe</span><span id="{sid}-s2" style="position:absolute;left:0;right:0;'
                     f'top:30px;opacity:0">Subscribed</span></div>'
                     f'<svg id="{sid}-bell" viewBox="0 0 64 64" width="90" height="90" style="transform-origin:50% 8%">'
                     f'<path d="M32 6c-11 0-18 9-18 20v12l-6 8h48l-6-8V26C50 15 43 6 32 6z" fill="#F4F1EA"/>'
                     f'<circle cx="32" cy="52" r="6" fill="#F4F1EA"/></svg></div>')
        dim = (f'<div id="{sid}-dim" style="position:absolute;inset:0;background:#000;opacity:0;pointer-events:none"></div>'
               if outro == "lights_off" else "")
        inner = (f'{bubble}{title}{card}<div id="{sid}-ch" data-box="goli" data-floor="{floor}" style="position:absolute;left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;'
                 f'height:{size}px"><div id="{sid}-act" style="position:absolute;inset:0"><div style="position:absolute;inset:0;{flip}">'
                 f'{layers}</div></div></div>{front}{dim}')
        self.parts.append(f'<section id="{sid}" class="scene clip" data-start="{t0:.3f}" data-duration="{dur:.3f}" '
                          f'style="z-index:{40 if place in ("corner", "lower", "side", "beside") else 1}"><div class="stage"><div class="cam">{inner}</div></div></section>')
        # 2026-11-13 (owner): when a scene needs his space, Goli steps aside (fades out) for it and comes back after;
        # nothing may ever overlap him
        te = t0          # when he comes in: later when the first scene of his run needs his space
        gaps = [(a, b) for a, b in getattr(self, "goli_gaps", []) if a < t0 + dur - 0.2 and b > t0 + 0.2] \
            if place in ("side", "corner", "lower") else []
        for a, b in gaps:
            if a <= t0 + 0.1 and b < t0 + dur - 0.3:
                te = max(te, b - 0.05)
        # 2026-11-14 (owner's frame of the 14 Nov video): his corner card steps aside with him, never left empty
        both = f"#{sid}-ch" + (f",#{sid}-bub" if place == "corner" else "")
        if te > t0:
            self.tw(f'tl.set("{both}",{{opacity:0}},{t0:.3f});')
        # entrance: he pops up from below the frame (in the studio he is already seated; the set eases in)
        if place == "lower":
            self.tw(f'tl.fromTo("#{sid}-ch",{{y:{size * 0.4:.0f}}},{{y:0,duration:.5,ease:"back.out(1.4)"}},{t0:.3f});')
            self.tw(f'tl.fromTo("#{sid}-low",{{opacity:0}},{{opacity:1,duration:.35}},{t0:.3f});')
        if place == "studio":
            self.tweens.extend(studio.motion(sid, t0, dur))
            # the set has its own neon GOLIDE sign: the corner mark steps aside while we are in the studio
            self.tw(f'tl.to("#brand .logo",{{opacity:0,duration:.2}},{t0:.3f});tl.to("#brand .logo",{{opacity:.92,duration:.3}},{t0 + dur:.3f});')
            if intro != "close_pull":
                self.tw(f'tl.fromTo("#{sid} .cam",{{scale:1.06}},{{scale:1.0,duration:{min(2.0, dur):.2f},ease:"power2.out"}},{t0:.3f});')
        elif stands:
            if te > t0:             # he is simply there; only back from a page that needed his space
                self.tw(f'tl.to("#{sid}-ch",{{opacity:1,duration:.35,ease:"power2.out"}},{te:.3f});')
        elif place in ("side", "beside"):
            self.tw(f'tl.fromTo("#{sid}-ch",{{x:{-w if self.fmt == "short" else w:.0f},opacity:0}},{{x:0,opacity:1,duration:.45,'
                    f'ease:"back.out(1.5)",immediateRender:{str(te == t0).lower()}}},{te:.3f});')
        elif place != "lower":
            self.tw(f'tl.fromTo("#{sid}-ch",{{y:{size * 0.5:.0f},opacity:0}},{{y:0,opacity:1,duration:.55,ease:"back.out(1.5)",'
                    f'immediateRender:{str(te == t0).lower()}}},{te:.3f});')
        # 2026-11-13 (owner): a later scene that needs his space: he fades aside for it and comes back after
        for a, b in gaps:
            if a <= t0 + 0.1:
                continue
            self.tw(f'tl.to("{both}",{{opacity:0,x:"+=60",duration:.28,ease:"power2.in"}},{a - 0.28:.3f});')
            if b < t0 + dur - 0.3:
                self.tw(f'tl.to("{both}",{{opacity:1,x:"-=60",duration:.35,ease:"power2.out"}},{b - 0.05:.3f});')
        if place == "corner":
            self.tw(f'tl.fromTo("#{sid}-bub",{{scale:.6,opacity:0}},{{scale:1,opacity:1,duration:.4,ease:"back.out(1.8)",'
                    f'immediateRender:{str(te == t0).lower()}}},{te:.3f});')
        self.cue("pop", t0 + 0.1)
        if place in ("full", "left", "right") and data.get("outro") != "end_card" and not data.get("subscribe"):
            for i in range(2):
                self.tw(f'tl.fromTo("#{sid}-pn{i}",{{y:{30 + 20 * i},opacity:0}},{{y:0,opacity:1,duration:.8,ease:"power3.out"}},{t0 + 0.2 + 0.15 * i:.3f});')
                self.tw(f'tl.to("#{sid}-pn{i}",{{y:{-14 + 28 * i},duration:{max(0.5, dur - 1):.2f},ease:"sine.inOut"}},{t0 + 1.0:.3f});')
            for i in range(5):
                self.tw(f'tl.to("#{sid}-d{i}",{{y:{-40 - 12 * i},x:{(-1) ** i * 18},duration:{dur:.2f},ease:"none"}},{t0:.3f});')
            self.tw(f'tl.fromTo("#{sid}-set .floor",{{backgroundPositionY:"0px"}},{{backgroundPositionY:"90px",duration:{dur:.2f},'
                    f'ease:"none"}},{t0:.3f});')
        self.bookends(sid, t0, dur, intro, outro, x, y, w, size)
        # breathing: a slow bob for the whole scene
        n = max(1, int(dur / 1.6))
        self.tw(f'tl.to("#{sid}-ch .{sid}-pose",{{y:-6,duration:.8,ease:"sine.inOut",yoyo:true,repeat:{2 * n - 1}}},{t0 + 0.6:.3f});')
        # 2026-11-13 (owner, point 4): pose changes MOVE: a small dip to gather, the old pose hands over to the new
        # one in a blink, the new one swings in from a slight turn and settles with an overshoot
        for k in range(1, len(poses)):
            at = t0 + float(poses[k]["at"])
            tilt = -5 if k % 2 else 4
            self.tw(f'tl.to("#{sid}-p{k - 1}",{{scaleY:.95,y:6,duration:.08,transformOrigin:"50% 100%",ease:"power2.in"}},{at - 0.1:.3f});')
            # one pose at a time (never two blended): the swap is instant, the swing does the moving
            self.tw(f'tl.set("#{sid}-p{k - 1}",{{opacity:0}},{at:.3f});tl.set("#{sid}-p{k}",{{opacity:1}},{at:.3f});')
            self.tw(f'tl.fromTo("#{sid}-p{k}",{{rotation:{tilt},scaleY:.94,scaleX:1.04,y:8,transformOrigin:"50% 100%"}},'
                    f'{{rotation:0,scaleY:1,scaleX:1,y:0,duration:.34,ease:"back.out(2.4)",immediateRender:false}},{at:.3f});')
        # reactions to what is said: a head tilt on a question, a hop on an exclamation, a lean toward the
        # content when something lands (a number, a metaphor, a 3D move)
        toward = -1 if mirror or place in ("corner",) else 1
        if place in ("side", "beside", "corner", "lower", "full", "left", "right"):
            last = -9.0
            for at, kind in getattr(self, "reacts", []):
                if not (t0 + 0.6 <= at <= t0 + dur - 0.8) or at - last < 1.6:
                    continue
                last = at
                if kind == "question":
                    self.tw(f'tl.to("#{sid}-act",{{rotation:{-6 * toward},duration:.3,ease:"power2.out",transformOrigin:"50% 100%"}},{at - 0.3:.3f});'
                            f'tl.to("#{sid}-act",{{rotation:0,duration:.5,ease:"power2.inOut"}},{at + 0.5:.3f});')
                elif kind == "exclaim":
                    self.tw(f'tl.to("#{sid}-act",{{y:-26,duration:.16,ease:"power2.out"}},{at - 0.2:.3f});'
                            f'tl.to("#{sid}-act",{{y:0,duration:.3,ease:"bounce.out"}},{at - 0.04:.3f});')
                else:
                    self.tw(f'tl.to("#{sid}-act",{{rotation:{4 * toward},x:{16 * toward},duration:.28,ease:"power2.out",transformOrigin:"50% 100%"}},{at - 0.1:.3f});'
                            f'tl.to("#{sid}-act",{{rotation:0,x:0,duration:.6,ease:"power2.inOut"}},{at + 0.9:.3f});')
        # lip sync: show one mouth shape at a time, in every pose layer
        last = None
        for c in cues:
            at = t0 + float(c["start"])
            if at >= t0 + dur:
                break
            v = c["value"]
            if v == last:
                continue
            if last:
                self.tw(f'tl.set("#{sid} [id$=-m{last}]",{{opacity:0}},{at:.3f});')
            else:
                self.tw(f'tl.set("#{sid} [id$=-mX]",{{opacity:0}},{at:.3f});')
            self.tw(f'tl.set("#{sid} [id$=-m{v}]",{{opacity:1}},{at:.3f});')
            last = v
        # eyes: the 3D renders look where each pose looks (no separate eyes to move)
        # blinks every 2.8 to 4.2 s (fixed pattern, so renders repeat exactly)
        at, gaps, i = t0 + 1.2, (3.1, 2.8, 4.2, 3.5, 2.4), 0
        while at < t0 + dur - 0.3:
            # owner 2026-11-25 ("real, not glitching, smooth"): half-closed, closed, half-closed, open (about 0.2 s);
            # every fourth one a double blink, as people do
            for b in ((0.0,) if i % 4 != 3 else (0.0, 0.32)):
                a_ = at + b
                self.tw(f'tl.set("#{sid} [id$=-half]",{{opacity:1}},{a_:.3f});tl.set("#{sid} [id$=-lid]",{{opacity:1}},{a_ + 0.05:.3f});'
                        f'tl.set("#{sid} [id$=-lid]",{{opacity:0}},{a_ + 0.12:.3f});tl.set("#{sid} [id$=-half]",{{opacity:0}},{a_ + 0.19:.3f});')
            at += gaps[i % len(gaps)]
            i += 1
        for i, w_ in enumerate(data.get("words") or []):
            wat = t0 + float(w_.get("at", 0.3 + i * 0.2))
            self.tw(f'tl.fromTo("#{sid}-w{i}",{{y:50,opacity:0}},{{y:0,opacity:1,duration:.4,ease:"back.out(1.6)"}},{wat:.3f});')

    @staticmethod
    def _in_studio(edit: dict[str, Any], cap: dict[str, Any]) -> bool:
        mid = (float(cap["start"]) + float(cap["end"])) / 2
        return any(sc["type"] == "host" and (sc.get("data") or {}).get("place") == "studio"
                   and sc["start"] <= mid < sc["start"] + sc["duration"] for sc in edit["scenes"])

    # ---- output
    def build(self, edit: dict[str, Any], out: Path) -> Path:
        self.uses_mascot = False
        self.uses_studio = False
        self.look = str(edit.get("look") or "glass")      # 2026-11-17: one 3D look per video
        self.goli_gaps = [tuple(g) for g in edit.get("goli_gaps") or []]
        self.reacts = reactions(edit)
        # the living studio (owner 2026-11-26): long studio scenes as the 3D room with the live Goli, when switched on
        # 2026-12-01 (owner: "push the long-form living 3D Goli and studio into Shorts"): the room plays on Shorts too,
        # framed for 9:16 by studio_live.js (TV above Goli, the caption band between them)
        self.live = bool(edit.get("live_studio")) and live_ready()
        # Shorts are long videos in 9:16 (owner 2026-11-25): the same switch makes the standing Goli under the proof live
        # 2026-12-24 (owner: "especially when he is standing, that's the only thing most people will be using"): the long
        # video's standing Goli is live again. The freeze came from too many WebGL contexts, one renderer per 3D block;
        # since 2026-12-01 all blocks share one (blockgl.js), and a filming machine loads only the 3D its span shows.
        self.live_side = bool(edit.get("live_studio")) and live_ready()
        self.spoken = [(float(w["at"]), str(w.get("text", ""))) for c in (edit.get("captions") or []) for w in c.get("words", [])]
        self.live_layers = {}
        self.side_hosts = []
        self.light = any((s.get("data") or {}).get("written") for s in edit["scenes"])
        for s in edit["scenes"]:
            s["_sid"] = f"s{self.n + 1}-"      # the layout check finds this scene's boxes by it
            self.zone = False if (s["type"] == "recipe_clip" and s["data"].get("full")) else (bool(s["data"].get("goli_zone")) or any(
                h["type"] == "host" and h["data"].get("place") in ("corner", "side")
                and min(h["start"] + h["duration"], s["start"] + s["duration"]) - max(h["start"], s["start"]) > 0.3
                for h in edit["scenes"])) if s["type"] != "host" else False
            self._boost = float((s.get("data") or {}).get("boost") or 1.0)
            getattr(self, s["type"])(float(s["start"]), float(s["duration"]), s["data"], s.get("in", "rise"))
        duration = float(edit.get("duration") or max(float(s["start"]) + float(s["duration"]) for s in edit["scenes"]))
        audio = ""
        if edit.get("audio"):
            name = self.asset(Path(edit["audio"]))
            audio = (f'<audio id="voice" class="clip" src="{name}" data-start="0" data-duration="{duration:.3f}" '
                     f'data-volume="1"></audio>')
        if self.uses_mascot:
            from .mascot import DEFS as MASCOT_DEFS

            from .mascot import outfit_defs

            audio += f'<svg width="0" height="0" style="position:absolute">{MASCOT_DEFS}</svg>'
            audio += "".join(outfit_defs(o) for o in sorted(self.outfits))
        if self.uses_studio:
            audio += studio.DEFS
        out.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ASSETS / "fonts", out / "fonts", dirs_exist_ok=True)
        shutil.copy(ASSETS / "gsap.min.js", out / "gsap.min.js")
        if getattr(self, "uses_three", False):     # three.js and the glass objects, only when a scene needs them
            three = ASSETS.parent / "three"
            (out / "three" / "g3d").mkdir(parents=True, exist_ok=True)
            shutil.copy(three / "lib" / "three.module.js", out / "three" / "three.module.js")
            shutil.copytree(three / "examples", out / "three" / "examples", dirs_exist_ok=True)
            shutil.copy(ASSETS / "g3d" / "glass3d.js", out / "three" / "g3d" / "glass3d.js")
            shutil.copy(ASSETS / "g3d" / "blockgl.js", out / "three" / "g3d" / "blockgl.js")   # one renderer for all blocks
        if getattr(self, "uses_hero", False):      # the hero models and their player
            shutil.copy(ASSETS / "g3d" / "hero3d.js", out / "three" / "g3d" / "hero3d.js")
            shutil.copy(ASSETS / "g3d" / "metaphor3d.js", out / "three" / "g3d" / "metaphor3d.js")
            shutil.copy(ASSETS / "g3d" / "goli_live.js", out / "three" / "g3d" / "goli_live.js")
            shutil.copytree(HERO_DIR, out / "hero", dirs_exist_ok=True)
        if getattr(self, "uses_live", False):      # the living studio: its players and the built room and Goli
            for f in ("goli_live.js", "studio_live.js"):
                shutil.copy(ASSETS / "g3d" / f, out / "three" / "g3d" / f)
            shutil.copytree(LIVE_DIR, out / "goli3d", dirs_exist_ok=True)
        (out / "media").mkdir(exist_ok=True)
        for name, src in self.files.items():
            shutil.copy(src, out / name)
        # captions (owner 2026-11-11: as in the illustration videos): the spoken words, each lighting up as
        # it is said, key terms in gold. Shorts: a band between the proof and Goli; long: low centre.
        caps = ""
        top = 1062 if self.fmt == "short" else self.h - 150
        # a live room on a Short has its TV above the caption band and Goli under it (studio_live.js portrait shot)
        studio_top = (1062 if getattr(self, "live", False) else 1592) if self.fmt == "short" else self.h - 150
        size = 60 if self.fmt == "short" else 50
        cap_list = edit.get("captions") or []
        if self.fmt == "short":
            cap_list[:] = short_lines(cap_list)
        cap_list.sort(key=lambda c: float(c["start"]))
        for i, c in enumerate(cap_list):         # a line leaves before the next one arrives: never two at once
            if i + 1 < len(cap_list):
                c["end"] = min(float(c["end"]), float(cap_list[i + 1]["start"]) - 0.01)
        # a line squeezed to nothing by the next one is dropped (otherwise it would never be hidden again);
        # in place, so the layout check keeps the same numbering
        cap_list[:] = [c for c in cap_list if float(c["end"]) - float(c["start"]) >= 0.15]
        for i, c in enumerate(cap_list):
            spans = "".join(f'<span id="c{i}w{j}" class="{"key" if j in c.get("keys", []) else ""}">{_e(w["text"])}</span>'
                            for j, w in enumerate(c["words"]))
            side = "" if self.fmt == "short" else "left:120px;right:600px;"     # long: clear of Goli on the right
            # the layout check (edit/layout.py) gives each caption the free band it needs
            ctop = c.get("top", top if not self._in_studio(edit, c) else studio_top)
            caps += (f'<div class="cap" id="c{i}" style="top:{ctop}px;font-size:{size}px;{side}">'
                     f'<div class="capin" data-box="caption" style="display:inline-block">{spans}</div></div>')
            self.tw(f'tl.set("#c{i}",{{opacity:1}},{float(c["start"]):.3f});tl.set("#c{i}",{{opacity:0}},{float(c["end"]):.3f});')
            for j, w in enumerate(c["words"]):
                at = max(float(c["start"]), float(w["at"]))
                self.tw(f'tl.fromTo("#c{i}w{j}",{{opacity:.38,scale:1}},{{opacity:1,scale:1.12,duration:.08,immediateRender:false}},{at:.3f});'
                        f'tl.to("#c{i}w{j}",{{scale:1,duration:.12}},{at + 0.08:.3f});')
        caps = f'<div id="caps">{caps}</div>' if caps else ""
        chapters = edit.get("chapters") or []
        from .mascot import logo_mark

        # 2026-11-12 (owner): the dotted logo only (no word) and no section label ("Intro", "01 · ...") in the corner
        brand = ('<div id="brand"><div class="logo" data-box="brand"><svg width="44" height="44" viewBox="-32 -32 64 64">'
                 f'{logo_mark(0, 0, 60, "#F4F1EA")}</svg></div>')
        chapters = []
        brand += '<div class="prog" id="prog"></div></div>'
        btw = [f'tl.fromTo("#prog",{{width:"0%"}},{{width:"100%",duration:{duration:.3f},ease:"none"}},0);']
        for i, c in enumerate(chapters):
            at = float(c["at"])
            if i:
                btw.append(f'tl.to("#chap{i - 1}",{{opacity:0,y:-10,duration:.25}},{at:.3f});')
            btw.append(f'tl.fromTo("#chap{i}",{{opacity:0,y:10}},{{opacity:1,y:0,duration:.35,ease:"power3.out"}},{at + 0.1:.3f});')
        # the layout check hides the brand marks during scenes where they would touch content
        for t in sorted(set(edit.get("brand_hide") or [])):
            sc = next((x for x in edit["scenes"] if x["type"] != "host" and x["start"] <= t < x["start"] + x["duration"]), None)
            if sc:
                a, b = float(sc["start"]), float(sc["start"]) + float(sc["duration"])
                btw.append(f'tl.set("#brand .logo",{{autoAlpha:0}},{a:.3f});tl.set("#brand .chap",{{visibility:"hidden"}},{a:.3f});'
                           f'tl.set("#brand .logo",{{autoAlpha:.92}},{b:.3f});tl.set("#brand .chap",{{visibility:"inherit"}},{b:.3f});')
        # 2026-12-22: the film's dark edges and the white corner mark are made for the dark set; off on the light stage
        # and the real pages, photos and chapter cards between written scenes stand on the same light stage
        for sc in edit["scenes"]:
            if (sc.get("data") or {}).get("written") or (self.light and sc["type"] in LIGHT_BLOCKS):
                a, b = float(sc["start"]), float(sc["start"]) + float(sc["duration"])
                btw.append(f'tl.set("#light",{{opacity:1}},{a:.3f});tl.set("#light",{{opacity:0}},{b - 0.002:.3f});'
                           f'tl.set("#finish",{{opacity:0}},{a:.3f});tl.set("#finish",{{opacity:1}},{b - 0.002:.3f});'
                           f'tl.set("#brand .logo",{{autoAlpha:0}},{a:.3f});tl.set("#brand .logo",{{autoAlpha:.92}},{b - 0.002:.3f});')
        self.tweens.extend(btw)
        page = f"""<!doctype html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width={self.w}, height={self.h}"><script src="gsap.min.js"></script>{G3D_LATER if getattr(self, "uses_three", False) else ""}{IMPORTMAP if getattr(self, "uses_three", False) else ""}
<style>{CSS}{":root{--cap-l:130px;--cap-r:160px}" if self.fmt == "short" else ""}</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-width="{self.w}" data-height="{self.h}" data-duration="{duration:.3f}">
<div class="bg" id="bg"></div><div class="glow" id="glow"></div>{'<div id="light"></div>' if self.light else ""}
{''.join(self.parts)}
{self.live_layers_html(duration) if getattr(self, "uses_live", False) else ""}
{audio}
{caps}
{brand}
<div class="finish" id="finish"></div><div class="grain"></div>
</div>
<script>
const tl=gsap.timeline({{paused:true}});
tl.fromTo("#glow",{{x:0,y:0}},{{x:-{self.w * 0.18:.0f},y:{self.h * 0.12:.0f},duration:{duration:.3f},ease:"sine.inOut"}},0);
tl.fromTo("#bg",{{x:0}},{{x:-48,duration:{duration:.3f},ease:"none"}},0);
{chr(10).join(self.tweens)}
{'Promise.all(window.__liveWaits||[]).then(function(){window.__timelines["main"]=tl;});' if (getattr(self, "uses_live", False) or getattr(self, "uses_hero", False)) else 'window.__timelines["main"]=tl;'}
</script></body></html>"""
        for cls, kind in (('class="card"', "card"), ('class="frame"', "card"), ('class="chip"', "chip"),
                          ('class="title"', "text"), ('class="tile"', "logo"), ('class="label"', "text"), ('class="num"', "text")):
            page = page.replace(cls, f'{cls} data-box="{kind}"')
        (out / "index.html").write_text(page, encoding="utf-8")
        (out / "sfx.json").write_text(json.dumps(sorted(self.sfx, key=lambda c: c["t"])), encoding="utf-8")
        return out / "index.html"

_JOINERS = {"the", "a", "an", "to", "of", "on", "in", "at", "for", "and", "or", "but", "with", "where", "that", "which",
            "from", "by", "as", "is", "are", "it", "its", "this", "these", "when", "what", "how", "your", "you", "can"}


def _headline(words: list[str]) -> list[str]:
    """What the TV may show of a sentence (owner 2026-12-01: "It uses 64 microphones on the" is a cut sentence): a
    short whole phrase as it is; a long or cut one (more than 7 words, or ending on a joining word) becomes its
    headline: the number with what it counts ("64 microphones", "9,000 Hz"), else its longest word."""
    if not words:
        return words
    cut = words[-1].strip(".,!?;:\"'").lower() in _JOINERS and not words[-1].rstrip().endswith((".", "?", "!"))
    if len(words) <= 7 and not cut:
        return words
    nums = [i for i, w in enumerate(words) if any(ch.isdigit() for ch in w)]
    if nums:
        i = nums[0]
        nxt = words[i + 1] if i + 1 < len(words) else ""
        out = [words[i]] + ([nxt] if nxt and not any(ch.isdigit() for ch in nxt) and nxt.lower().strip(".,") not in _JOINERS else [])
    else:
        out = [max(words, key=lambda w: len(w.strip(".,!?\"'")))]
    return [w.strip(".,!?;:") for w in out]

