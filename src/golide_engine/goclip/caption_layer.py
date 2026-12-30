"""Captions as a layer of their own (owner 30 Dec 2026: "captions got to be optional for every clip, like you click it, it updates").

An edit is finished without captions (<clip>-base.mp4). Beside it stands <clip>-caps.json: every line with its words and their times, and where the
edit's graphics need the line smaller, between two frames, or not at all. The captions are drawn on a clear strip (remotion/library/bake.tsx) and laid
over the base: another style or colour is a minute of a machine, no model, no new edit. Studio's page draws the same code live.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LOOKS = ("block", "serif", "pill", "fill", "poster", "marker", "plate")
VARIANTS = ("", "clean", "box")
TOP = 500                         # the strip's place on the picture (bake.tsx STRIP)
COLOUR = "#ffd60a"
OWN_WORDS = {"paparazzi", "freeze", "comic", "wordmask", "stack", "marker", "outline"}     # these shots write the line themselves
LIGHT = {"snap", "bars", "shove", "nummask"}                                              # these stand on a light ground
FONTS = {"Serif.woff2": "InstrumentSerif-Italic.woff2", "Bricolage.woff2": "Bricolage-ExtraBold.woff2", "Archivo.woff2": "ArchivoBlack.woff2", "Cap.ttf": "Poppins-ExtraBold.ttf"}


def style_of(look: str, colour: str, variant: str = "") -> dict:
    """What was asked, cleaned: an unknown style or colour never reaches the drawing."""
    return {"look": look if look in LOOKS else "block", "colour": colour.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", colour or "") else COLOUR, "variant": variant if variant in VARIANTS else ""}


def spans(rows, length: float) -> list[dict]:
    out = []
    for r in rows or []:
        try:
            a, z = max(0.0, float(r["from"])), min(length, float(r["to"]))
        except (KeyError, TypeError, ValueError):
            continue
        if z - a > 0.05:
            out.append({"from": round(a, 3), "to": round(z, 3), **({"light": True} if r.get("light") else {}), **({"y": int(r["y"])} if r.get("y") else {})})
    return sorted(out, key=lambda s: s["from"])


def layer(lines: list[dict], length: float, told: dict | None = None) -> dict:
    told = told or {}
    return {"v": 1, "duration": round(float(length), 3), "captions": lines, **{k: spans(told.get(k), length) for k in ("pictures", "cards", "without")}, **({"places": told["places"]} if told.get("places") else {})}


def of_plan(plan: dict) -> dict:
    """The layer of a library edit: read from the edit's own plan."""
    bare = lambda x: re.sub(r"[^a-z0-9 ]", "", str(x).lower())
    pictures, cards, without = [], [], []
    for s in plan["scenes"]:
        span, items = {"from": s["from"], "to": s["to"]}, (s.get("block") or {}).get("items") or []
        if s.get("stage"):                       # the shared screen: the line stands on the seam of its two cards
            cards.append({**span, "y": 640})
        if s["shot"] in OWN_WORDS:
            without.append(span)
        elif s.get("two"):
            cards.append(span)
        elif items and not s.get("stage"):
            pictures.append({**span, **({"light": True} if s["shot"] in LIGHT else {})})
        for c in plan["captions"] if items and s["shot"] not in OWN_WORDS else []:       # the graphic shows this very word already: it is not written twice
            if s["from"] - .001 <= c["from"] < s["to"]:
                shown = "".join(f" {bare(i['text'])} " for i in items if i.get("text") and c["from"] >= i["at"] - .2)
                if shown and f" {bare(' '.join(w['text'] for w in c['words']))} " in shown:
                    without.append({"from": c["from"], "to": c["to"]})
    return layer(plan["captions"], plan["duration"], {"pictures": pictures, "cards": cards, "without": without})


def lines_of(clip: Path, words: list[dict], length: float) -> list[dict]:
    from .auto_edit import loud_words
    from .library_edit import captions_pro
    return captions_pro(words, length, loud_words(clip, words))


def bake(base: Path, the_layer: dict, style: dict, work: Path, out: Path) -> Path:
    """The captions drawn and laid over the edit; its sound is copied as it is."""
    shutil.rmtree(work, ignore_errors=True); public = work / "public"; public.mkdir(parents=True)
    for name, file in FONTS.items():
        shutil.copy(ROOT / "assets/fonts/captions" / file, public / name)
    props, strip, browser = work / "props.json", work / "strip.mov", os.getenv("REMOTION_BROWSER")
    props.write_text(json.dumps({"layer": the_layer, "look": style["look"], "accent": style["colour"], "variant": style.get("variant", "")}, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["npx", "remotion", "render", "library/bake.tsx", "captions", str(strip.resolve()), f"--props={props.resolve()}", f"--public-dir={public.resolve()}", "--muted", "--codec=prores", "--prores-profile=4444",
                    "--image-format=png", "--pixel-format=yuva444p10le", "--bundle-cache=false", "--log=error", f"--concurrency={os.cpu_count() or 2}", *([f"--browser-executable={browser}"] if browser else [])], cwd=ROOT / "remotion", check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(base), "-i", str(strip), "-filter_complex", f"[0:v][1:v]overlay=0:{TOP}:eof_action=pass:format=auto,format=yuv420p[v]", "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", "-map_metadata", "-1", str(out)], check=True)
    return out


def finish(done: Path, clip: Path, sheet: Path, lines: Path) -> dict:
    """The owner's edit as Claude hands it over (no captions in it): its layer is written and the captions laid over it."""
    told = json.loads(sheet.read_text(encoding="utf-8"))
    try:
        said = json.loads((done / "spans.json").read_text(encoding="utf-8"))
        said = said if isinstance(said, dict) else {}
    except (OSError, ValueError):
        said = {}
    if (done / "stage.json").exists():      # the shared screen: the line stands on the seam of the two cards
        from .stage import for_captions
        seen = for_captions(json.loads((done / "stage.json").read_text(encoding="utf-8")))
        said = {**said, "pictures": [], "cards": [], "places": seen["places"], "without": [*seen["without"], *(said.get("without") or [])]}
    kit = told.get("style") or {}
    style = style_of(kit.get("caption_font") or "block", kit.get("caption_color") or str(said.get("accent") or ""), kit.get("caption_look") or "")
    the_layer = layer(json.loads(lines.read_text(encoding="utf-8")), told["duration"], said)
    try:                                    # no effect ever covers a word
        from .stage import clean_sound
        if clean_sound(done / "final.mp4", clip, done / "sound.mp4"):
            (done / "sound.mp4").replace(done / "final.mp4")
    except Exception as error:  # noqa: BLE001 - the edit keeps the sound it has
        print(json.dumps({"goclip_sound": "not used", "error": str(error)[:200]}), flush=True)
    (done / "final.mp4").replace(done / "base.mp4")
    (done / "caps.json").write_text(json.dumps({**the_layer, "style": style}, ensure_ascii=False), encoding="utf-8")
    bake(done / "base.mp4", the_layer, style, done.parent / "caps-work", done / "final.mp4")
    print(json.dumps({"goclip_captions": style, "lines": len(the_layer["captions"])}), flush=True)
    return style


def change(job: str, n: int, folder: Path, order: str) -> None:
    """captions:<look>:<colour>[:<variant>] on a finished clip, the owner's or a customer's."""
    from .pro_edit import _store, main as pro
    import sys
    _, look, colour, variant = (order.split(":") + ["", "", ""])[:4]
    style, base = style_of(look, colour, variant), f"temp/goclip/{job}/goclip-{n:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    for end in ("base.mp4", "caps.json"):
        subprocess.run(["curl", "-sSfL", "-o", str(folder / end), _store()._presign("GET", f"{base}-{end}", 900)], check=True)
    told = json.loads((folder / "caps.json").read_text(encoding="utf-8"))
    (folder / "caps.json").write_text(json.dumps({**told, "style": style}, ensure_ascii=False), encoding="utf-8")
    bake(folder / "base.mp4", told, style, folder / "caps-work", folder / "final.mp4")
    sys.argv = ["pro_edit", "captions", job, str(n), str(folder)]
    pro()


def safe_change(job: str, n: int, folder: Path, order: str) -> None:
    """A change that fails leaves the clip exactly as it was, and the clip's page says so."""
    from .pro_edit import report
    try:
        change(job, n, folder, order)
    except (Exception, SystemExit) as error:  # noqa: BLE001 - the finished edit is untouched: this is told, not raised
        print(json.dumps({"goclip_captions": "failed", "why": str(error)[:300]}), flush=True)
        report(job, n, "captions-failed")


if __name__ == "__main__":
    import sys
    if sys.argv[1] == "finish":            # finish <done> <clip.mp4> <clip.json> <captions.json>
        finish(*(Path(a) for a in sys.argv[2:6]))
    else:                                  # change <job> <n> <folder> <order>
        safe_change(sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]), sys.argv[5])
