"""The light of a talking clip (owner 30 Dec 2026: "the actual video got to be lit professionally, podcast vibe ... someone is even surprised they
seen their clips like that").

  grade   the footage's own colours put right first (edit/footage.py, the Lightroom step: white balance, blacks, whites, midtones);
  part    the person and the room told apart on every picture (a 250 KB model, Apache-2.0, on the processor);
  light   the room goes down and out of focus, two lamps come up in it behind him (the warm one, and a cool one across), a soft key from the lamp's
          side shapes him, an edge light runs along his outline where the lamps stand.
Nothing of him is redrawn and no skin is lightened: his face keeps the brightness the grade gave it, the room gives way around it. A screen
recording, a page or a picture without a person is left alone.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PERSON_MODEL = ROOT / "assets" / "goclip" / "person_landscape.tflite"
WARM, COOL = (72, 148, 255), (178, 118, 46)            # blue, green, red
ROOM = 0.50                      # how much of its light the room keeps


def person(net, frame):
    """How much every point belongs to a person, 0 to 1, small (256 x 144)."""
    import cv2
    import numpy as np
    small = cv2.cvtColor(cv2.resize(frame, (256, 144), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    net.setInput(small.transpose(2, 0, 1)[None])
    out = np.squeeze(net.forward())
    if out.ndim == 3:
        out = out[..., -1] if out.shape[-1] <= 2 else out[-1]
    if out.min() < -0.01 or out.max() > 1.01:
        out = 1 / (1 + np.exp(-out))
    return out.astype(np.float32)


def edge_true(guide, mask, r: int = 9, eps: float = 2e-3):
    """The soft mask pulled onto the picture's own edges (a guided filter)."""
    import cv2
    box = lambda a: cv2.boxFilter(a, -1, (2 * r + 1, 2 * r + 1))
    mi, mp = box(guide), box(mask)
    a = (box(guide * mask) - mi * mp) / (box(guide * guide) - mi * mi + eps)
    return (box(a) * guide + box(mp - a * mi)).clip(0, 1)


def _lamp(shape, x, y, r):
    import numpy as np
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot(xx / w - x, (yy / h - y) * h / w) / r
    return np.exp(-d * d)


class Room:
    """One camera's light: kept while the camera stays, so nothing flickers."""

    def __init__(self, side: int, shape, strength: float = 1.0):
        import numpy as np
        h, w = shape
        self.side, self.k = side, strength
        warm, cool = (.06, .94) if side < 0 else (.94, .06)
        a, b = _lamp(shape, warm, .16, .42), _lamp(shape, cool, .52, .46)
        self.glow = (a[..., None] * np.float32(WARM) * .50 + b[..., None] * np.float32(COOL) * .42) * strength
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        across = (xx / w - .5) * 2 * side                      # 1 on the lamp's side
        self.key = 1 + .07 * strength * np.clip(across, -1, 1)
        fall = np.clip((yy / h - .55) / .45, 0, 1)
        self.key *= 1 - .22 * strength * fall ** 1.5           # the light dies toward the table
        self.across = across
        self.mask = None

    def __call__(self, net, frame):
        import cv2
        import numpy as np
        h, w = frame.shape[:2]
        sh = self.glow.shape[:2]
        raw = cv2.resize(person(net, frame), (sh[1], sh[0]), interpolation=cv2.INTER_LINEAR)
        small = cv2.resize(frame, (sh[1], sh[0]), interpolation=cv2.INTER_AREA)
        guide = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
        m = edge_true(guide, np.clip((raw - .25) / .55, 0, 1))
        self.mask = m if self.mask is None else self.mask + .55 * (m - self.mask)
        m = self.mask
        soft = cv2.GaussianBlur(small, (0, 0), sh[1] / 150).astype(np.float32)
        room = soft * (1 - (1 - ROOM) * self.k)
        room = room + self.glow * (.35 + .65 * (soft.mean(axis=2, keepdims=True) / 255) ** .6) * (1 - room / 400)      # the lamps light the wall: more where the wall is light
        # the edge: a thin line inside his outline, brighter on the side of the lamp behind him
        inside = cv2.GaussianBlur(m, (0, 0), sh[1] / 190)
        rim = np.clip(m - inside, 0, 1) * 2.4 * (m > .5)
        warm_side, cool_side = np.clip(self.across, 0, 1) ** .7, np.clip(-self.across, 0, 1) ** .7
        up = np.clip(1.15 - np.arange(sh[0], dtype=np.float32)[:, None] / sh[0], .25, 1)
        line = (rim * up)[..., None] * (warm_side[..., None] * np.float32(WARM) * .85 + cool_side[..., None] * np.float32(COOL) * .8) * self.k
        big = lambda a: cv2.resize(a.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        M = big(m)[..., None]
        him = frame.astype(np.float32) * big(self.key)[..., None] + big(line)
        return np.clip(him * M + big(room) * (1 - M), 0, 255).astype(np.uint8)


def lamp_side(frames: list, faces: list) -> int:
    """The side the room is already lit from (-1 left, 1 right), read on the face: the light we add comes from there too."""
    import cv2
    import numpy as np
    lean = []
    for frame, f in zip(frames, faces):
        if not f:
            continue
        x, y, h = f
        half = int(h * .38)
        grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        y0, y1, x = max(0, int(y - half)), int(y + half), int(x)
        left, right = grey[y0:y1, max(0, x - half):x], grey[y0:y1, x:x + half]
        if left.size and right.size:
            lean.append(float(right.mean() - left.mean()))
    return -1 if lean and float(np.median(lean)) < 0 else 1


def light(source: Path, out: Path, strength: float = 1.0) -> bool:
    """The clip in its new light; False (and nothing written) when there is nobody to light."""
    import cv2
    import numpy as np

    from ..edit.footage import colour, runs_of
    from .clip import all_faces, probe
    from .talkers import shot_at
    info = probe(source)
    every = 0.4
    faces = all_faces(source, info, every)
    if sum(bool(f) for f in faces) < 0.35 * max(1, len(faces)):
        return False
    folder = out.with_suffix("")
    folder.mkdir(parents=True, exist_ok=True)
    frames_n = int(info["duration"] * info["fps"])
    graded = colour(source, runs_of(source, [(0, frames_n)]), folder)
    # where the cameras change, and which camera each stretch is
    cap, cuts, was, i, thumbs, looks = cv2.VideoCapture(str(graded)), [0], None, 0, [], []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        tiny = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32).mean(axis=2)
        if was is not None and (np.abs(tiny - was).mean() > 26 or (tiny.std() > 4 and np.corrcoef(tiny.ravel(), was.ravel())[0, 1] < .5)):
            cuts.append(i)
        if len(looks) < len(cuts):
            looks.append(tiny); thumbs.append([])
        if i % 25 == 5 and len(thumbs[-1]) < 6:
            thumbs[-1].append((i, frame))
        was = tiny; i += 1
    cap.release()
    cams: list[dict] = []
    which = []
    for n, tiny in enumerate(looks):
        same = next((c for c in cams if np.corrcoef(c["tiny"].ravel(), tiny.ravel())[0, 1] > .82), None)
        if same is None:
            pick = [(f, (faces[min(len(faces) - 1, int(k / info["fps"] / every))] or [None])) for k, f in thumbs[n]]
            many = float(np.mean([len([v for v in p if v]) for _, p in pick])) if pick else 0
            side = lamp_side([f for f, _ in pick], [max([v for v in p if v], key=lambda v: v[2], default=None) for _, p in pick])
            w, h = int(info["width"]), int(info["height"])
            scale = min(1.0, 640 / w)
            same = {"tiny": tiny, "person": many >= .5, "room": Room(side, (round(h * scale), round(w * scale)), strength)}
            cams.append(same)
        which.append(same)
    net = cv2.dnn.readNetFromTFLite(str(PERSON_MODEL))
    sink = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{int(info['width'])}x{int(info['height'])}", "-r", f"{info['fps']:.3f}", "-i", "-",
                             "-i", str(source), "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p", "-c:a", "copy", str(out)], stdin=subprocess.PIPE)
    cap, i, at = cv2.VideoCapture(str(graded)), 0, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        while at + 1 < len(cuts) and i >= cuts[at + 1]:
            at += 1
            which[at]["room"].mask = None
        cam = which[at]
        sink.stdin.write((cam["room"](net, frame) if cam["person"] else frame).tobytes()); i += 1
    cap.release(); sink.stdin.close()
    if sink.wait():
        raise RuntimeError("the lit clip failed to encode")
    print(json.dumps({"goclip_light": len(cams), "cuts": len(cuts) - 1}), flush=True)
    return True
