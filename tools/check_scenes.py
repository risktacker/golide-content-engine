"""The gate for written scenes (owner 2026-12-22): run in the scene writer's folder by the writer and again by the
workflow. Every scene is there, whole, the right size and length, never empty, its words inside the content box, and no
number on it that nobody said. Prints what is wrong and exits 1; makes out/sheet.jpg."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

REPO_WORDS = ("shotcraft", "vincentwei", "remotion", "jianying")
NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                         "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def unsaid(seen: str, said: str) -> list[str]:
    """Figures of 2 digits or more on screen that are neither said nor planned."""
    allowed = {m.replace(",", "").strip(".") for m in re.findall(r"\d[\d.,]*", said)}
    allowed |= {NUMBERS[w] for w in re.findall(r"[a-z]+", said.lower()) if w in NUMBERS}
    return sorted({n for n in (m.replace(",", "").strip(".") for m in re.findall(r"\d[\d.,]*", seen))
                   if len(n.replace(".", "")) >= 2 and n not in allowed})


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def his_words(ocr, beat: dict, frames: int) -> str:
    """Every word that is already in his own picture (a screen he shows, a sign behind him): those are not ours to judge."""
    cap, out = cv2.VideoCapture(f"public/footage/{beat['id']}.mp4"), []
    for f in (0.05, 0.35, 0.65, 0.96):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f * frames))
        ok, frame = cap.read()
        out += [str(r[1]) for r in (ocr(frame)[0] or [])] if ok else []
    cap.release()
    return plain(" ".join(out))


def picture_words(ocr, beat: dict) -> str:
    """What is written inside the scene's own real pictures (2026-12-26): a score on a chess stream is real, not made up by us."""
    out = []
    for p in beat.get("real") or []:
        im = cv2.imread(f"public/real/{p['file']}")
        for size in (1.0, 1.6) if im is not None else ():
            out += [str(r[1]) for r in (ocr(cv2.resize(im, None, fx=size, fy=size))[0] or [])]
    return " ".join(out)


def on_face(face, l: float, t: float, r: float, u: float) -> bool:
    """Words over more than a sliver of a face (its box a little smaller: chins and hair may touch)."""
    x, y, w, h = face
    x, y, w, h = x + .12 * w, y + .1 * h, .76 * w, .8 * h
    return (min(r, x + w) - max(l, x)) > 0.06 * w and (min(u, y + h) - max(t, y)) > 0.06 * h


def main() -> int:
    data = json.loads(Path("scenes.json").read_text(encoding="utf-8"))
    (w, h), (x0, y0, x1, y1) = data["size"], data["content_box"]
    try:
        from rapidocr_onnxruntime import RapidOCR
        ocr = RapidOCR()
    except ImportError:
        ocr = None
        print("note: no text reader on this machine, the words are not checked")
    wrong, tiles = [], []
    footage = data.get("brief") == "footage-edit-brief"      # the owner's own video (2026-12-25)
    find = cv2.FaceDetectorYN.create("face_detection_yunet_2023mar.onnx", "", (w, h), 0.7, 0.3, 50) if footage else None
    for f in sorted(Path("src/scenes").glob("*.tsx")) if footage else ():
        if re.search(r"<(OffthreadVideo|Video|Html5Video)\b", f.read_text(encoding="utf-8")):
            wrong.append(f"{f.stem}: his picture is played outside the kit's Footage, his lips can leave his words")
    for b in data["beats"]:
        clip = Path("out") / f"{b['id']}.mp4"
        if not clip.exists():
            wrong.append(f"{b['id']}: not rendered")
            continue
        cap = cv2.VideoCapture(str(clip))
        frames = []
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frames.append(frame) if len(frames) % 5 == 0 or len(frames) >= b["frames"] - 2 else frames.append(None)
        cap.release()
        n = len(frames)
        if n < b["frames"]:
            wrong.append(f"{b['id']}: {n} frames, it needs {b['frames']}")
        if not n:
            continue
        looked = [k for k in range(n) if frames[k] is not None]
        size = frames[looked[0]].shape[1], frames[looked[0]].shape[0]
        if size != (w, h):
            wrong.append(f"{b['id']}: size {size[0]}x{size[1]}, not {w}x{h}")
            continue
        # nothing to see in the content box: hardly any edges (a soft stage has none)
        edges = {k: float((cv2.Canny(cv2.resize(frames[k][y0:y1, x0:x1], None, fx=.5, fy=.5), 40, 120) > 0).mean()) for k in looked}
        empty = [k for k in looked if k >= 12 and edges[k] < 0.0015]
        if empty:
            wrong.append(f"{b['id']}: nothing on screen at " + ", ".join(f"{k / 30:.1f}s" for k in empty[:6]))
        # a picture that stands still too long
        small = [cv2.cvtColor(cv2.resize(frames[k], (320, int(320 * h / w)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for k in looked]
        still, longest, at = 0, 0, 0
        for a in range(1, len(small)):
            moved = float((cv2.absdiff(small[a], small[a - 1]) > 12).mean()) > 0.0004
            still = 0 if moved else still + looked[a] - looked[a - 1]
            if still > longest:
                longest, at = still, looked[a]
        if longest > 105:
            wrong.append(f"{b['id']}: nothing moves for {longest / 30:.1f} s (until {at / 30:.1f}s)")
        own = his_words(ocr, b, n) if footage and ocr else ""
        said = b["said"] + " " + json.dumps(b.get("storyboard") or [], ensure_ascii=False)
        said += " " + picture_words(ocr, b) if ocr else ""
        for f in (0.35, 0.65, 0.96) if ocr else ():
            k = min(looked, key=lambda q: abs(q - f * n))
            faces = find.detect(frames[k])[1] if footage else None
            for box, text, sure in ocr(frames[k])[0] or []:
                bx = np.array(box)
                if float(sure) < 0.75 or len(text.strip()) < 2 or (own and plain(text) in own and plain(text) not in plain(b["said"])):
                    continue
                l, t, r, u = bx[:, 0].min(), bx[:, 1].min(), bx[:, 0].max(), bx[:, 1].max()
                if faces is not None and any(on_face(f[:4], l, t, r, u) for f in faces if f[3] > .08 * h):
                    wrong.append(f"{b['id']}: the words {text!r} at {k / 30:.1f}s stand on a face")
                if l < x0 - 25 or t < y0 - 25 or r > x1 + 25 or u > y1 + 25:
                    wrong.append(f"{b['id']}: the words {text!r} at {k / 30:.1f}s leave the content box {data['content_box']}")
                for bad in () if data.get("brief") == "client-video-brief" else unsaid(text, said):      # a client's own screens show sample figures
                    wrong.append(f"{b['id']}: the number {bad} at {k / 30:.1f}s is not said")
                if any(q in text.lower().replace(" ", "") for q in REPO_WORDS):
                    wrong.append(f"{b['id']}: a repo or author name is on screen ({text!r})")
        row = []
        for f in (0.1, 0.4, 0.7, 0.97):
            tile = frames[min(looked, key=lambda q: abs(q - f * n))].copy()
            outside = np.ones((h, w), bool)
            outside[y0:y1, x0:x1] = False
            tile[outside] = (tile[outside] * 0.75 + np.array([180, 105, 255]) * 0.25).astype(np.uint8)
            tile = cv2.resize(tile, (480, int(480 * h / w)), interpolation=cv2.INTER_AREA)
            cv2.putText(tile, f"{b['id']} {f * n / 30:.1f}s", (8, tile.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, .5, (0, 0, 0), 1, cv2.LINE_AA)
            row.append(tile)
        tiles.append(np.hstack(row))
    if tiles:
        cv2.imwrite("out/sheet.jpg", np.vstack(tiles), [cv2.IMWRITE_JPEG_QUALITY, 82])
    for line in dict.fromkeys(wrong):
        print(line)
    print(f"{len(data['beats'])} scenes checked, {len(set(wrong))} problems")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
