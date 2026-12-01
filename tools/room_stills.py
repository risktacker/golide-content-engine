"""Stills of the living studio as a Short plays it (owner 2026-12-01: preview in minutes, not a full film).

Builds a 22 s Short studio scene with a picture on the TV (so Goli walks to it), then draws the room at chosen moments,
with the phone crop and the caption band marked, into one sheet."""
import json, sys, tempfile
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from golide_engine.edit.compose import IMPORTMAP, Composer


def main(out: str) -> None:
    work = Path(tempfile.mkdtemp())
    pic = work / "page.png"
    Image.new("RGB", (1280, 720), (240, 240, 245)).save(pic)
    words = [{"text": w, "at": 0.3 + i * 0.4} for i, w in enumerate("It uses 64 microphones on the back to find the sound.".split())]
    edit = {"format": "short", "duration": 22.0, "live_studio": True,
            "captions": [{"start": 0, "end": 22, "words": words, "keys": []}],
            "scenes": [{"type": "host", "start": 0.0, "duration": 22.0, "data": {"place": "studio", "screen": str(pic),
                        "cues": [{"start": 0.0, "value": "X"}, {"start": 0.3, "value": "B"}], "poses": [], "words": []}}]}
    comp = work / "c"
    page = Composer("short", outfit="royal").build(edit, comp).read_text()
    plan = json.loads(page.split("plan: ", 1)[1].split("});", 1)[0])
    plan["camera"] = plan.get("camera", []) + [{"at": 18.6, "shot": "wide", "dur": 0.01}, {"at": 20.0, "shot": "close", "dur": 0.01}]
    plan["duration"] = 22.0
    print("camera", plan["camera"], flush=True)
    (comp / "room.html").write_text(
        '<html><body style="margin:0;background:#000"><canvas id="r" width="1080" height="1920"></canvas>' + IMPORTMAP +
        '<script type="module">import { mountStudio } from "./three/g3d/studio_live.js";'
        f'mountStudio(document.getElementById("r"), {{base: "./goli3d", kit: "royal", glasses: "round", plan: {json.dumps(plan)}}})'
        '.then((f) => { window.F = f; }).catch((e) => console.log("ERR " + e));</script></body></html>')
    times = [0.5, 2.6, 4.5, 6.0, 7.2, 9.0, 11.0, 12.5, 15.0, 17.8, 19.2, 21.0]
    shots = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.on("console", lambda m: print("console:", m.text[:200], flush=True))
        pg.goto((comp / "room.html").as_uri())
        pg.wait_for_function("() => !!window.F", timeout=600000)
        for t in times:
            pg.evaluate("(t) => window.F(t)", t)
            p = work / f"t{t:05.1f}.png"
            pg.locator("#r").screenshot(path=str(p))
            shots.append((t, p))
            print("still", t, flush=True)
        b.close()
    Path(out).mkdir(parents=True, exist_ok=True)
    W, H = 360, 640
    sheet = Image.new("RGB", (W * 6, H * 2), "black")
    for i, (t, p) in enumerate(shots):
        im = Image.open(p).convert("RGB")
        d = ImageDraw.Draw(im)
        d.rectangle((130, 230, 1080 - 160, 1920), outline=(0, 255, 0), width=4)          # phone crop
        d.rectangle((130, 1062, 1080 - 160, 1205), outline=(255, 0, 0), width=5)         # caption band
        d.text((20, 20), f"{t:.1f}s", fill=(255, 255, 0))
        sheet.paste(im.resize((W, H)), ((i % 6) * W, (i // 6) * H))
    sheet.save(Path(out) / "room-stills.png")


if __name__ == "__main__":
    main(sys.argv[1])
