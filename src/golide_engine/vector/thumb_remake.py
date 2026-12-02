"""Thumbnail remake (owner 2026-12-02: "check what is working and we recreate"; "we suck at thumbnails, they lack
motion and life"). The model video's thumbnail is copied element for element: its background colour and light, its
hero object as big and as lit as theirs, Goli in the person's place doing the person's action, its few huge words.
A remake is DATA (a spec), drawn by the house HTML engine (`thumb_engine.shoot`), so any composition can be copied
instead of the old fixed desk designs.

Spec:
  bg:     CSS background (a gradient), e.g. "radial-gradient(...)"
  lights: [{x, y, r, color, a}]            soft glows painted on the background
  items:  [{kind, ...}] drawn back to front:
          app   {logo, x, y, size, rot, bg, fg, glow}           a real app tile (its real logo), lit from behind
          card  {x, y, w, h, rot, ry, top, bottom, label, figures}  a tilted phone card (our own stick figures)
          jar   {x, y, w, h, glow, inside: app}                  a glowing glass jar with an app tile floating inside
          crown {x, y, size, rot}
          laptop{x, y, w}
          arrow {x1, y1, x2, y2, color}
  goli:   {pose, expression, x, bottom, h, upper, mirror, front: [items drawn over him]}
  words:  [{text, x, y, size, color, glow, stroke, font, rot}]
"""
from __future__ import annotations

import html as _html
from typing import Any

from PIL import Image

from . import logos
from . import thumb_engine as E
from . import thumb_styles as T


def _logo_svg(name: str, size: float, fill: str) -> str:
    icon = logos.find(name)
    if not icon:
        raise ValueError(f"no real logo for {name!r}")
    return icon["svg"].replace("<svg ", f'<svg fill="{fill}" width="{size}" height="{size}" ', 1)


def _app(it: dict) -> str:
    s = int(it.get("size", 220))
    glow = it.get("glow", "rgba(255,140,60,.85)")
    bg = it.get("bg", "linear-gradient(145deg,#ff9b5a,#e2562a)")
    fg = it.get("fg", "#ffffff")
    return (f'<div data-qa="tile" style="position:absolute;left:{it["x"]}px;top:{it["y"]}px;width:{s}px;height:{s}px;'
            f'border-radius:24%;background:{bg};display:flex;align-items:center;justify-content:center;'
            f'transform:rotate({it.get("rot", 0)}deg);'
            f'box-shadow:0 0 {s * .35:.0f}px {s * .12:.0f}px {glow},0 {s * .1:.0f}px {s * .2:.0f}px rgba(0,0,0,.35),'
            f'inset 0 3px 0 rgba(255,255,255,.55),inset 0 -{s * .06:.0f}px {s * .12:.0f}px rgba(0,0,0,.18)">'
            f'{_logo_svg(it["logo"], s * .58, fg)}</div>')


def _stick(color: str, x: float, y: float, k: float, pose: int) -> str:
    """One of our own stick figures (a circle head, a line body, limbs in one of a few action poses)."""
    arms = [((-18, 10), (18, 10)), ((-20, -8), (22, 14)), ((-16, 18), (24, -12))][pose % 3]
    legs = [((-14, 40), (14, 40)), ((-20, 38), (12, 42)), ((-6, 42), (20, 36))][pose % 3]
    pts = lambda p: f"{x + p[0] * k:.0f},{y + p[1] * k:.0f}"
    return (f'<g stroke="{color}" stroke-width="{7 * k:.1f}" stroke-linecap="round" fill="none">'
            f'<circle cx="{x}" cy="{y - 30 * k}" r="{12 * k}" fill="{color}"/>'
            f'<line x1="{x}" y1="{y - 18 * k}" x2="{x}" y2="{y + 18 * k}"/>'
            f'<polyline points="{pts(arms[0])} {x},{y - 8 * k:.0f} {pts(arms[1])}"/>'
            f'<polyline points="{pts(legs[0])} {x},{y + 18 * k:.0f} {pts(legs[1])}"/></g>')


def _card(it: dict) -> str:
    w, h = int(it.get("w", 200)), int(it.get("h", 360))
    figs = "".join(_stick(c, w * (0.3 + 0.4 * i / max(1, len(it.get("figures", [])) - 1 or 1)), h * 0.5, w / 160, i)
                   for i, c in enumerate(it.get("figures", ["#7d2ae8", "#e8322a"])))
    return (f'<div data-qa="shot" style="position:absolute;left:{it["x"]}px;top:{it["y"]}px;width:{w}px;height:{h}px;'
            f'border-radius:20px;overflow:hidden;border:4px solid #fff;'
            f'transform:perspective(900px) rotateY({it.get("ry", 0)}deg) rotate({it.get("rot", 0)}deg);'
            f'box-shadow:0 20px 50px rgba(0,0,0,.55);background:linear-gradient({it.get("top", "#a8d8f0")} 62%,'
            f'{it.get("bottom", "#6b8f3a")} 62%)">'
            f'<svg width="{w}" height="{h}" style="position:absolute;inset:0">{figs}</svg>'
            f'<div style="position:absolute;left:12px;bottom:10px;font:900 {w * .2:.0f}px P9;color:#fff;'
            f'text-shadow:0 3px 8px rgba(0,0,0,.6)">&#9654;{_html.escape(str(it.get("label", "")))}</div></div>')


def _jar(it: dict) -> str:
    w, h, g = int(it.get("w", 300)), int(it.get("h", 480)), it.get("glow", "#5dff6a")
    bubbles = "".join(f'<div style="position:absolute;left:{(i * 37) % (w - 30) + 10}px;top:{(i * 71) % (h - 120) + 40}px;'
                      f'width:{8 + i % 4 * 4}px;height:{8 + i % 4 * 4}px;border-radius:50%;'
                      f'border:2px solid rgba(220,255,220,.75)"></div>' for i in range(14))
    inside = it.get("inside")
    inner = _app(dict(inside, x=(w - inside.get("size", 180)) / 2, y=h * .28)) if inside else ""
    return (f'<div data-qa="shot" style="position:absolute;left:{it["x"]}px;top:{it["y"]}px;width:{w}px;height:{h}px">'
            f'<div style="position:absolute;inset:0;border-radius:40px/24px;overflow:hidden;'
            f'background:linear-gradient(90deg,rgba(40,160,60,.55),rgba(90,255,110,.35) 45%,rgba(30,120,40,.6));'
            f'box-shadow:0 0 120px 30px {g}66,inset 0 0 40px rgba(200,255,200,.4);border:3px solid rgba(220,255,220,.5)">'
            f'{bubbles}{inner}</div>'
            f'<div style="position:absolute;left:-14px;right:-14px;bottom:-40px;height:70px;border-radius:14px;'
            f'background:linear-gradient(#2a2d33,#0d0e11)"></div>'
            f'<div style="position:absolute;left:-10px;right:-10px;top:-30px;height:46px;border-radius:12px;'
            f'background:linear-gradient(#3a3d44,#15171b)"></div></div>')


def _crown(it: dict) -> str:
    s = int(it.get("size", 140))
    return (f'<svg data-qa="tile" style="position:absolute;left:{it["x"]}px;top:{it["y"]}px;transform:rotate({it.get("rot", 0)}deg);'
            f'filter:drop-shadow(0 8px 14px rgba(0,0,0,.45))" width="{s}" height="{s * .8:.0f}" viewBox="0 0 100 80">'
            '<defs><linearGradient id="gd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe680"/>'
            '<stop offset="1" stop-color="#d89a1c"/></linearGradient></defs>'
            '<path d="M8 70 L4 22 L28 44 L50 8 L72 44 L96 22 L92 70 Z" fill="url(#gd)" stroke="#a86d08" stroke-width="3"/>'
            '<rect x="8" y="64" width="84" height="12" rx="3" fill="#e9b53a" stroke="#a86d08" stroke-width="3"/>'
            '<circle cx="50" cy="48" r="7" fill="#e0203a"/><circle cx="28" cy="54" r="5" fill="#2a7de0"/>'
            '<circle cx="72" cy="54" r="5" fill="#2a7de0"/></svg>')


def _laptop(it: dict) -> str:
    w = int(it.get("w", 420))
    return (f'<div data-qa="shot" style="position:absolute;left:{it["x"]}px;top:{it["y"]}px;width:{w}px;height:{w * .62:.0f}px;'
            f'border-radius:22px 22px 6px 6px;background:linear-gradient(160deg,#8a8d94,#4b4e55);'
            f'box-shadow:0 20px 40px rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center">'
            f'{_logo_svg(it.get("logo", "apple"), w * .16, "#2b2d31")}</div>')


def _arrow(it: dict) -> str:
    c = it.get("color", "#111")
    x1, y1, x2, y2 = it["x1"], it["y1"], it["x2"], it["y2"]
    mx, my = (x1 + x2) / 2 + 60, (y1 + y2) / 2 - 20
    return (f'<svg style="position:absolute;inset:0" width="{E.W}" height="{E.H}"><defs><marker id="ah" markerWidth="8" '
            f'markerHeight="8" refX="4" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8 Z" fill="{c}"/></marker></defs>'
            f'<path d="M{x1} {y1} Q{mx} {my} {x2} {y2}" stroke="{c}" stroke-width="12" fill="none" stroke-linecap="round" '
            f'marker-end="url(#ah)"/></svg>')


DRAW = {"app": _app, "card": _card, "jar": _jar, "crown": _crown, "laptop": _laptop, "arrow": _arrow}


def _word(w: dict) -> str:
    glow = w.get("glow")
    shadow = (f"0 0 {w.get('size', 120) * .25:.0f}px {glow},0 0 {w.get('size', 120) * .5:.0f}px {glow}" if glow
              else "0 6px 14px rgba(0,0,0,.35)")
    stroke = f"-webkit-text-stroke:{w['stroke'][0]}px {w['stroke'][1]};" if w.get("stroke") else ""
    box = (f"background:{w['box']};padding:4px 26px 10px;border-radius:18px;" if w.get("box") else "")
    fill = ' data-fill="1"' if w.get("fill") else ""
    return (f'<div class="title" data-qa="title" data-fit="{w.get("fit", 1220)}"{fill} style="left:{w["x"]}px;top:{w["y"]}px;'
            f'font:900 {w.get("size", 120)}px {w.get("font", "P9")};color:{w.get("color", "#fff")};{stroke}{box}'
            f'letter-spacing:{w.get("spacing", -2)}px;text-shadow:{shadow};transform:rotate({w.get("rot", 0)}deg)">'
            f'{_html.escape(w["text"])}</div>')


def _light(l: dict) -> str:
    r = int(l.get("r", 300))
    return (f'<div style="position:absolute;left:{l["x"] - r}px;top:{l["y"] - r}px;width:{2 * r}px;height:{2 * r}px;'
            f'border-radius:50%;background:radial-gradient(circle,{l.get("color", "#4d7dff")} 0%,transparent 70%);'
            f'opacity:{l.get("a", .7)}"></div>')


def html(spec: dict[str, Any]) -> str:
    body = "".join(_light(l) for l in spec.get("lights", []))
    body += "".join(DRAW[it["kind"]](it) for it in spec.get("items", []))
    g = spec.get("goli")
    if g:
        cut = T.goli(g.get("pose", "talk"), "royal", "C", g.get("expression"), int(g.get("h", 640)), g.get("upper", .8))
        if g.get("mirror"):
            cut = cut.transpose(Image.FLIP_LEFT_RIGHT)
        body += E._goli_html(cut, g.get("x", 640), g.get("bottom", 720))
        body += "".join(DRAW[it["kind"]](it) for it in g.get("front", []))
    body += "".join(_word(w) for w in spec.get("words", []))
    return E._page(body, spec.get("bg", "#0b1020"))


def render(spec: dict[str, Any]) -> tuple[Image.Image, list[str]]:
    img, hits = E.shoot(html(spec))
    return E.finish(img), hits
