"""Every shot of GoClip's library on a stand-in speaker, with short and long words and the face high, middle and low (free, no model, no footage of
anyone): the sheet is looked at before a shot may be used. usage: library_stills.py <folder> [shot,shot]"""
import json, os, shutil, subprocess, sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MARK = "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 4.5 5 9.5H7z"
SAMPLES = {
    "words": [["Nobody", "expected", "this"], ["this", "little", "edge", "breaks", "the", "immersion", "completely"]],
    "number": [dict(value=900, prefix="$", label="for the phone"), dict(value=7300, group=True, suffix="", label="milliamp hours of battery")],
    "percent": [dict(value=41, suffix="%", label="faster charging"), dict(value=99, suffix="%", label="screen to body ratio")],
    "name": [dict(name="Apple", mark=MARK, ink="#111111"), dict(name="Google Nest Hub Max", src="photo.jpg", credit="Photo: A Name / CC BY 4.0")],
    "photo": [dict(name="Tim Cook", src="photo.jpg", credit="Photo: A Name / CC BY 4.0"), dict(name="Google Nest Hub Max", src="photo.jpg", credit="Photo: A Name / CC BY 4.0")],
    "list": [["Cameras", "Sensors", "Displays", "Computers"], ["The same bezels", "The very same resolution", "Size"]],
    "trend": [dict(label="graphics performance", up=True), dict(label="price", up=False)],
    "two": [["OnePlus 15", "OnePlus 16"], ["99 dollars", "The older Snapdragon chip"]],
}
KIND = {**dict.fromkeys(("chips", "tiles", "drum"), "list"), **dict.fromkeys(("climb", "bars"), "trend"), **dict.fromkeys(("stack", "marker", "outline"), "words"), "card": None, "halo": None, "lock": None, "strips": None, "crash": None, "whip": None, **dict.fromkeys(("paparazzi", "freeze", "comic", "wordmask"), "words"), **dict.fromkeys(("slam", "nummask", "wheel", "tape"), "number"), **dict.fromkeys(("needle", "dots"), "percent"),
        **dict.fromkeys(("spotlight", "tilt", "snap"), "name"), "flashphoto": "photo", **dict.fromkeys(("versusslam", "versusframe", "slider", "shove"), "two")}
FACES = [(540, 560, 420), (700, 860, 330)] if not os.getenv("MIDDLE") else [(540, 700, 400), (430, 760, 360)] if os.environ["MIDDLE"] == "1" else [(520, 640, 775), (560, 700, 700)]
CAPS = [("HE SAYS", 118), ("THESE WORDS", 104)]


def speaker(out: Path, face, seconds=4) -> None:
    x, y, h = face
    video = cv2.VideoWriter(str(out.with_suffix(".avi")), cv2.VideoWriter_fourcc(*"MJPG"), 30, (1080, 1920))
    room = np.zeros((1920, 1080, 3), np.uint8)
    for r in range(1920):
        room[r] = (70 + r // 28, 62 + r // 34, 58 + r // 40)
    for i in range(6):
        cv2.rectangle(room, (40 + i * 180, 180 + (i % 3) * 120), (170 + i * 180, 420 + (i % 3) * 120), ((60, 120, 190), (150, 110, 60), (90, 150, 90))[i % 3], -1)
    room = cv2.GaussianBlur(room, (0, 0), 14)
    for f in range(int(seconds * 30)):
        im, dx = room.copy(), int(14 * np.sin(f / 9))
        cv2.ellipse(im, (x + dx // 2, y + int(h * 1.75)), (int(h * 1.15), int(h * 1.1)), 0, 180, 360, (92, 58, 40), -1, cv2.LINE_AA)
        cv2.rectangle(im, (x + dx // 2 - int(h * 1.15), y + int(h * 1.75)), (x + dx // 2 + int(h * 1.15), 1920), (92, 58, 40), -1)
        cv2.ellipse(im, (x + dx, y), (int(h * .39), h // 2), 0, 0, 360, (88, 124, 176), -1, cv2.LINE_AA)
        cv2.ellipse(im, (x + dx, y - int(h * .2)), (int(h * .41), int(h * .36)), 0, 180, 360, (28, 26, 30), -1, cv2.LINE_AA)
        for e in (-1, 1):
            cv2.circle(im, (x + dx + e * h // 7, y - h // 20), h // 28, (20, 20, 20), -1, cv2.LINE_AA)
        cv2.ellipse(im, (x + dx, y + h // 5), (h // 10, h // 40 + int(h / 24 * abs(np.sin(f / 3)))), 0, 0, 360, (50, 40, 110), -1, cv2.LINE_AA)
        video.write(im)
    video.release()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out.with_suffix(".avi")), "-pix_fmt", "yuv420p", "-g", "15", str(out)], check=True)
    out.with_suffix(".avi").unlink()


def main(folder: Path, only: list[str]) -> None:
    shots, moments = [k for k in KIND if not only or k in only], (0.14, 0.34, 0.6, 0.95)
    rows = []
    for v, face in enumerate(FACES):
        public = folder / f"public{v}"
        shutil.rmtree(public, ignore_errors=True); public.mkdir(parents=True)
        shutil.copy(ROOT / "assets/fonts/captions/Poppins-ExtraBold.ttf", public / "Cap.ttf"); shutil.copy(ROOT / "assets/fonts/captions/InstrumentSerif-Italic.woff2", public / "Serif.woff2")
        long = 2.6
        speaker(public / "clip.mp4", face, len(shots) * long + 1)
        pic = np.full((900, 1200, 3), (150, 120, 70), np.uint8); cv2.circle(pic, (600, 330), 170, (120, 160, 210), -1); cv2.ellipse(pic, (600, 900), (330, 380), 0, 180, 360, (60, 50, 40), -1); cv2.imwrite(str(public / "photo.jpg"), pic)
        if os.getenv("SHOT"):                               # a customer's own wide screenshot in the picture shots
            pic = np.full((900, 1600, 3), 250, np.uint8); cv2.rectangle(pic, (0, 0), (1600, 90), (60, 40, 30), -1); cv2.putText(pic, "Your shop", (40, 62), 0, 1.6, (255, 255, 255), 4, cv2.LINE_AA)
            for c in range(4):
                cv2.rectangle(pic, (40 + c * 390, 160), (380 + c * 390, 600), (190 - 30 * c, 170, 120 + 30 * c), -1); cv2.putText(pic, f"Item {c + 1}  $2{c}", (50 + c * 390, 670), 0, 1.3, (40, 40, 40), 3, cv2.LINE_AA)
            cv2.imwrite(str(public / "photo.jpg"), pic)
        scenes, caps = [], []
        for i, shot in enumerate(shots):
            t0, kind = i * long, KIND[shot]
            b = None
            if kind == "words":
                words = SAMPLES[kind][v]; b = {"type": "phrase", "items": [{"text": w, "at": t0 + .15 + .22 * k} for k, w in enumerate(words)], "key": 1 if v == 0 else 5}
            elif kind == "list":
                b = {"type": "list", "items": [{"text": w, "at": t0 + .15 + .5 * k} for k, w in enumerate(SAMPLES[kind][v])]}
            elif kind == "trend":
                b = {"type": "trend", "items": [{"text": "", "at": t0 + .5}], **SAMPLES[kind][v]}
            elif kind == "two":
                b = {"type": "versus", "items": [{"text": w, "at": t0 + .15 + .8 * k} for k, w in enumerate(SAMPLES[kind][v])]}
            elif kind in ("name", "photo"):
                d = dict(SAMPLES[kind][v]); b = {"type": "picture", "items": [{"text": d.pop("name"), "at": t0 + .15}], **d}
                if os.getenv("SHOT"):
                    b.pop("mark", None); b.pop("credit", None); b.update(src="photo.jpg", own=True, ratio=1600 / 900)
            elif kind:
                b = {"type": "number", "items": [{"text": "", "at": t0 + .35}], **SAMPLES[kind][v]}
            scenes.append({"from": round(t0, 3), "to": round(t0 + long, 3), "shot": shot, "zoom": 1.2, "push": .04, **({"block": b} if b else {})})
            text, size = CAPS[v]; caps.append({"from": t0, "to": t0 + long, "size": size, "words": [{"text": w, "at": t0 + k * .3, "key": k == 1} for k, w in enumerate((text if not os.getenv("TIER") else "this is what nobody saw" if v else "the biggest flaw").split())]})
        plan = {"duration": round(len(shots) * long, 3), "look": ("sky", "paper")[v] if not os.getenv("LOOK") else os.environ["LOOK"], "tier": os.getenv("TIER", "starter"), "accent": "#ffd60a", "captionLook": "", "hook": "", "face": dict(zip("xyh", face)), "scenes": scenes, "captions": caps}
        (folder / f"plan{v}.json").write_text(json.dumps(plan))
        want = [[int((i + m) * long * 30) for m in moments] for i in range(len(shots))]
        shot_dir = folder / f"frames{v}"; shot_dir.mkdir(exist_ok=True)
        subprocess.run(["node", "library/stills.mjs", str((folder / f"plan{v}.json").resolve()), str(public.resolve()), str(shot_dir.resolve()), "0.3", ",".join(str(f) for w in want for f in w)], cwd=ROOT / "remotion", check=True)
        rows.append([[cv2.imread(str(shot_dir / f"f{f}.jpeg")) for f in w] for w in want])
    per = 2
    for page in range(0, len(shots), per):
        lines = []
        for i in range(page, min(page + per, len(shots))):
            line = np.hstack([f for v in range(len(FACES)) for f in rows[v][i]]); cv2.putText(line, shots[i], (8, 28), 0, .8, (0, 0, 0), 5); cv2.putText(line, shots[i], (8, 28), 0, .8, (255, 255, 255), 2); lines.append(line)
        cv2.imwrite(str(folder / f"sheet{page // per}.jpg"), np.vstack(lines), [cv2.IMWRITE_JPEG_QUALITY, 88])


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2].split(",") if len(sys.argv) > 2 else [])
