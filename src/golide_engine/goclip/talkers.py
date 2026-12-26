"""Who is talking, and what about (Pro, owner 2026-12-26: "track not just one face ... separate the frames into two within one frame. The one
talking on top and what they are talking about or looking at below").

From the UNCROPPED wide source:
  follow   every face through the picture, a new set after every cut of the source;
  hear     the one whose mouth moves with the voice (mouth against forehead, so a nod is not speech) is the talker;
  frame    one person who fills the picture: the 9:16 crop follows him. More people, or a small face beside something: two frames, the talker on
           top, below him the point of attention: what moves on the screen they watch, else the person he talks to.
No model is asked and nothing is paid: OpenCV's face finder (YuNet), the sound's own loudness, and rules.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .clip import FACE_MODEL, OUT_H, OUT_W, backdrop, probe

LOOK = 0.2                       # a face is looked for every 0.2 s
TOP = (40, 150, 1000, 760)       # the talker's frame on the 9:16 canvas: x, y, width, height
LOW = (40, 1050, 1000, 660)      # the point of attention
SEAM = (910, 1050)               # the captions' own band between them
RADIUS = 46
FULL = 0.30                      # a face this high (of the picture) fills it
HOLD = 1.4                       # seconds a talker keeps the frame at least


@dataclass
class Track:
    shot: int
    seen: list = field(default_factory=list)       # (time, x, y, height)
    stir: list = field(default_factory=list)       # (time, mouth movement less forehead movement)

    def at(self, t: float):
        near = min(self.seen, key=lambda s: abs(s[0] - t))
        return near if abs(near[0] - t) <= 1.0 else None

    @property
    def size(self) -> float:
        return sorted(s[3] for s in self.seen)[len(self.seen) // 2]


def _patch(grey, cx, cy, w, h):
    import cv2
    x0, y0, x1, y1 = int(max(0, cx - w / 2)), int(max(0, cy - h / 2)), int(min(grey.shape[1], cx + w / 2)), int(min(grey.shape[0], cy + h / 2))
    if x1 - x0 < 4 or y1 - y0 < 3:
        return None
    return cv2.resize(grey[y0:y1, x0:x1], (24, 14), interpolation=cv2.INTER_AREA).astype("float32")


def follow(segment: Path) -> tuple[list[Track], list[float], list, dict]:
    """Every face, the times of the source's own cuts, and where the picture moves (a small map per second, faces left out)."""
    import cv2
    import numpy as np
    info = probe(segment)
    w, h, fps = int(info["width"]), int(info["height"]), info["fps"]
    k = min(1.0, 1280 / w)
    dw, dh = int(w * k), int(h * k)
    finder = cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (dw, dh), 0.6, 0.3, 5000)
    cap, look, stir = cv2.VideoCapture(str(segment)), max(1, round(fps * LOOK)), max(1, round(fps / 12.5))
    tracks: list[Track] = []
    cuts, live, shot, small_was, i = [0.0], [], 0, None, 0
    patches: dict[int, tuple] = {}
    heat, heats = np.zeros((36, 64), np.float32), []
    while cap.grab():
        if i % stir and i % look:
            i += 1
            continue
        ok, frame = cap.retrieve()
        if not ok:
            break
        t = i / fps
        grey = cv2.cvtColor(cv2.resize(frame, (dw, dh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        small = cv2.resize(grey, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)
        if small_was is not None:
            moved = np.abs(small - small_was)
            if moved.mean() > 26 or np.corrcoef(small.ravel(), small_was.ravel())[0, 1] < 0.55:
                cuts.append(t); shot += 1; live = []; patches = {}          # the source cut to another picture
            else:
                heat = heat * .97 + np.clip(moved - 3, 0, 40)
        small_was = small
        if i % look == 0:
            _, found = finder.detect(cv2.resize(frame, (dw, dh), interpolation=cv2.INTER_AREA))
            free = list(live)
            for f in sorted(found if found is not None else [], key=lambda f: -f[3]):
                x, y, fh = (f[0] + f[2] / 2) / k, (f[1] + f[3] / 2) / k, f[3] / k
                if fh < 0.045 * h:
                    continue
                close = [q for q in free if np.hypot(q.seen[-1][1] - x, q.seen[-1][2] - y) < 0.9 * max(fh, q.seen[-1][3]) and 0.5 < fh / q.seen[-1][3] < 2 and t - q.seen[-1][0] < 1.6]
                if close:
                    q = min(close, key=lambda q: np.hypot(q.seen[-1][1] - x, q.seen[-1][2] - y)); free.remove(q)
                else:
                    q = Track(shot); tracks.append(q); live.append(q)
                q.seen.append((t, x, y, fh))
                eyes, mouth = ((f[4] + f[6]) / 2, (f[5] + f[7]) / 2), ((f[10] + f[12]) / 2, (f[11] + f[13]) / 2)
                q.marks = (mouth, eyes, f[3]); patches.pop(id(q), None)
            heats.append((t, heat.copy()))
        for q in live:
            if t - q.seen[-1][0] > 0.5:
                continue
            (mx, my), (ex, ey), fh = q.marks
            now = (_patch(grey, mx, my + .04 * fh, .46 * fh, .30 * fh), _patch(grey, ex, ey - .12 * fh, .5 * fh, .30 * fh))
            was = patches.get(id(q))
            if was and all(p is not None for p in (*now, *was)):
                gap = [float(np.abs((a - a.mean()) - (b - b.mean())).mean()) / (12 + float(b.std())) for a, b in zip(now, was)]
                q.stir.append((t, max(0.0, gap[0] - 0.8 * gap[1])))
            patches[id(q)] = now
        i += 1
    cap.release()
    return [q for q in tracks if len(q.seen) >= 3], cuts, heats, info


def loudness(segment: Path, step: float = 0.1) -> list[float]:
    """How loud the voice is every 0.1 s, 0 to 1 (its own loudest tenth is 1)."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(segment), "-ac", "1", "-ar", "8000", "-af", "highpass=f=150,lowpass=f=3200", "-f", "s16le", "-"], capture_output=True).stdout
    sound = np.frombuffer(raw, np.int16).astype(np.float32)
    n = int(8000 * step)
    if len(sound) < n:
        return [0.0]
    level = np.sqrt((sound[:len(sound) // n * n].reshape(-1, n) ** 2).mean(axis=1))
    top = float(np.percentile(level, 90)) or 1.0
    return [float(min(1.0, v / top)) for v in level]


def talker_at(tracks: list[Track], loud: list[float], length: float, step: float = 0.2) -> list[Track | None]:
    """The one who talks, every 0.2 s: his mouth moves while there is a voice. He keeps the frame until another is clearly the one."""
    import numpy as np
    n = int(length / step) + 1
    marks = np.zeros((len(tracks), n), np.float32)
    for r, q in enumerate(tracks):
        usual = float(np.median([v for _, v in q.stir])) if q.stir else 0.0
        total, count = np.zeros(n), np.zeros(n)
        for t, v in q.stir:
            c = int(t / step)
            if c < n:
                voice = loud[min(len(loud) - 1, int(t / 0.1))]
                total[c] += v * (0.25 + voice); count[c] += 1
        row = np.divide(total, np.maximum(count, 1))
        row = np.convolve(row, np.hanning(9) / np.hanning(9).sum(), mode="same")      # about 0.8 s each way
        here = np.zeros(n, bool)
        for s in q.seen:
            c = int(s[0] / step); here[max(0, c - 2):c + 3] = True
        marks[r] = np.where(here, row + 0.15 * usual + 1e-4 * q.size / 100, 0)
    out: list[Track | None] = []
    now, since = None, 0.0
    for c in range(n):
        best = int(np.argmax(marks[:, c])) if len(tracks) else -1
        if best < 0 or marks[best, c] <= 0:
            now = None
        elif now is None or marks[now, c] <= 0:
            now, since = best, c * step
        elif best != now and c * step - since >= HOLD:
            ahead = marks[:, c:c + int(0.8 / step)].mean(axis=1)
            if ahead[best] > 1.3 * ahead[now]:
                now, since = best, c * step
        out.append(tracks[now] if now is not None else None)
    return out


def _box(cx, cy, bw, bh, w, h):
    bw, bh = min(bw, w), min(bh, h)
    return (float(min(max(cx - bw / 2, 0), w - bw)), float(min(max(cy - bh / 2, 0), h - bh)), float(bw), float(bh))


def head(face, panel, w, h):
    """The talker in his frame: head in the upper half, shoulders in, never tighter than the picture can carry."""
    _, x, y, fh = face
    bh = min(h, max(2.7 * fh, 0.20 * h)); bw = bh * panel[2] / panel[3]
    if bw > w:
        bw = w; bh = bw * panel[3] / panel[2]
    return _box(x, y + 0.22 * bh, bw, bh, w, h)


def attention(heat, faces: list, talker, w: int, h: int):
    """What they look at: the part of the picture, away from every face, that moves (a film, a game, a slide being used). None when
    there is no such part."""
    import numpy as np
    m = heat.copy()
    for _, x, y, fh in faces:                           # a face with its shoulders and hands is not the screen
        x0, x1 = (x - 1.5 * fh) / w * 64, (x + 1.5 * fh) / w * 64
        y0, y1 = (y - .9 * fh) / h * 36, (y + 3.2 * fh) / h * 36
        m[int(max(0, y0)):int(max(0, y1)) + 1, int(max(0, x0)):int(max(0, x1)) + 1] = 0
    hot = m > max(4.0, 0.25 * float(m.max()))
    if hot.mean() < 0.035:
        return None
    ys, xs = np.nonzero(hot)
    x0, x1, y0, y1 = np.percentile(xs, 4), np.percentile(xs, 96) + 1, np.percentile(ys, 4), np.percentile(ys, 96) + 1
    area = (x1 - x0) * (y1 - y0) / (64 * 36)
    if area < 0.06 or hot.sum() < 0.22 * (x1 - x0) * (y1 - y0):
        return None
    aspect, pad = LOW[2] / LOW[3], 1.06
    bw, bh = (x1 - x0) / 64 * w * pad, (y1 - y0) / 36 * h * pad
    bw, bh = max(bw, bh * aspect), max(bh, bw / aspect)
    if bw > w or bh > h:
        s = min(w / bw, h / bh); bw, bh = bw * s, bh * s
    return _box((x0 + x1) / 2 / 64 * w, (y0 + y1) / 2 / 36 * h, bw, bh, w, h)


def direct(tracks: list[Track], cuts: list[float], heats: list, talking: list, w: int, h: int, length: float, step: float = 0.2) -> list[dict]:
    """The frames of the clip: [{from, to, kind: one | two | wide, top, low}], each at least HOLD long inside a shot of the source."""
    import numpy as np
    n, rows = len(talking), []
    for c in range(n):
        t = c * step
        shot = sum(1 for x in cuts if x <= t + .01) - 1
        faces = [(q, q.at(t)) for q in tracks if q.shot == shot and q.at(t)]
        q = talking[c]
        if not faces or q is None:
            rows.append(("wide", None, None)); continue
        others = [(o, s) for o, s in faces if o is not q]
        size = q.size / h
        heat = min(heats, key=lambda e: abs(e[0] - t))[1] if heats else np.zeros((36, 64), np.float32)
        screen = attention(heat, [s for _, s in faces], q, w, h) if size < FULL else None
        if screen:
            rows.append(("two", q, "screen"))
        elif others and max(o.size for o, _ in others) > 0.4 * q.size:
            last = [talking[j] for j in range(c, max(-1, c - 60), -1) if talking[j] is not None and talking[j] is not q and talking[j].shot == shot]
            pick = last[0] if last else max(others, key=lambda e: e[0].size)[0]
            rows.append(("two", q, pick))
        elif size < 0.14:
            rows.append(("two", q, "all"))                 # one small person in a wide picture: he, and the picture he stands in
        else:
            rows.append(("one", q, None))
    out: list[dict] = []
    for c, row in enumerate(rows):
        t = c * step
        new_shot = any(abs(x - t) < step / 2 + .01 for x in cuts[1:])
        if out and not new_shot and out[-1]["row"][0] == row[0] and out[-1]["row"][1] is row[1] and (out[-1]["row"][2] is row[2] or out[-1]["row"][2] == row[2]):
            out[-1]["to"] = t + step
        elif out and not new_shot and (t - out[-1]["from"] < HOLD or not any(r[0] == row[0] and r[1] is row[1] for r in rows[c + 1:c + 4])):
            out[-1]["to"] = t + step                       # a blink is not a change
        else:
            out.append({"from": t, "to": t + step, "row": row})
    out[-1]["to"] = length
    for a, b in zip(out, out[1:]):
        a["to"] = b["from"]
    screens = {}
    for g in out:
        if g["row"][2] == "screen":                         # one steady window on the screen for the whole stretch
            ts = np.arange(g["from"], g["to"], 0.6)
            found = [b for b in (attention(min(heats, key=lambda e: abs(e[0] - t))[1], [q.at(t) for q in tracks if q.at(t)], None, w, h) for t in ts) if b]
            g["screen"] = tuple(float(np.median([b[k] for b in found])) for k in range(4)) if found else (0.0, 0.0, float(w), float(h))
    return out


def _ease(path: list, still: float, k: float = 0.12) -> list:
    """The camera: still for small moves, after him for real ones."""
    out, now = [], None
    for p in path:
        if now is None:
            now = list(p)
        else:
            far = max(abs(p[0] - now[0]), abs(p[1] - now[1])) > still
            for j in range(4):
                now[j] += (p[j] - now[j]) * (k if far else 0.02)
        out.append(tuple(now))
    return out


def _corner(r: int = RADIUS):
    """How much of the picture shows in its top left corner (a quarter circle), 0 to 1."""
    import numpy as np
    y, x = np.mgrid[0:r, 0:r] + 0.5
    return np.clip(r - np.hypot(r - x, r - y) + 0.5, 0, 1)[..., None].astype(np.float32)


def _set(canvas, picture, panel, corner):
    """The picture into its frame with round corners; only the four corners are mixed, the rest is copied."""
    import numpy as np
    x, y, pw, ph = panel
    under, r = canvas[y:y + ph, x:x + pw], len(corner)
    for rows, flip in ((slice(0, r), False), (slice(ph - r, ph), True)):
        for cols, turn in ((slice(0, r), False), (slice(pw - r, pw), True)):
            m = corner[::-1] if flip else corner
            m = m[:, ::-1] if turn else m
            picture[rows, cols] = (picture[rows, cols] * m + under[rows, cols] * (1 - m)).astype(np.uint8)
    canvas[y:y + ph, x:x + pw] = picture


def frame(segment: Path, out: Path) -> list[dict]:
    """The clean 9:16 copy with one or two frames in it, and when which stands. The glow is the library's (the customer's colour)."""
    import cv2
    import numpy as np
    tracks, cuts, heats, info = follow(segment)
    w, h, fps, length = int(info["width"]), int(info["height"]), info["fps"], info["duration"]
    talking = talker_at(tracks, loudness(segment), length)
    plan = direct(tracks, cuts, heats, talking, w, h, length)
    step = 0.1
    for g in plan:
        ts = np.arange(g["from"], g["to"] + step, step)
        kind, q, low = g["row"]
        where = lambda who, t: who.at(t) or min(who.seen, key=lambda s: abs(s[0] - t))
        if kind == "one":
            cw = h * OUT_W / OUT_H
            g["a"] = _ease([_box(where(q, t)[1], h / 2, cw, h, w, h) for t in ts], 0.06 * cw)
        elif kind == "two":
            g["a"] = _ease([head(where(q, t), TOP, w, h) for t in ts], 0.10 * q.size)
            if low == "screen":
                g["b"] = [g["screen"]] * len(ts)
            elif low == "all":
                g["b"] = [_box(w / 2, h / 2, h * LOW[2] / LOW[3], h, w, h)] * len(ts)
            else:
                g["b"] = _ease([head(where(low, t), LOW, w, h) for t in ts], 0.10 * low.size)
    sink = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}", "-r", f"{fps:.3f}", "-i", "-", "-i", str(segment), "-map", "0:v", "-map", "1:a?", "-shortest",
                             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    corner, cap, i, at = _corner(), cv2.VideoCapture(str(segment)), 0, 0

    def cut(picture, box, size):
        x, y, bw, bh = box
        m = np.float32([[size[0] / bw, 0, -x * size[0] / bw], [0, size[1] / bh, -y * size[1] / bh]])
        return cv2.warpAffine(picture, m, size, flags=cv2.INTER_CUBIC if size[0] > bw else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)

    while True:
        ok, picture = cap.read()
        if not ok:
            break
        t = i / fps
        while at < len(plan) - 1 and t >= plan[at]["to"] - 1e-6:
            at += 1
        g = plan[at]
        j = min(int((t - g["from"]) / step), len(g.get("a", [0])) - 1)
        if g["row"][0] == "one":
            canvas = cut(picture, g["a"][j], (OUT_W, OUT_H))
        else:
            canvas = backdrop(picture)
            if g["row"][0] == "two":
                for panel, path in ((TOP, g["a"]), (LOW, g["b"])):
                    _set(canvas, cut(picture, path[j], panel[2:]), panel, corner)
            else:
                ph = round(h * OUT_W / w); canvas[420:420 + ph] = cv2.resize(picture, (OUT_W, ph), interpolation=cv2.INTER_AREA)
        sink.stdin.write(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).tobytes()); i += 1
    cap.release(); sink.stdin.close()
    if sink.wait():
        raise RuntimeError("the framed clip failed to encode")
    name = {id(q): n for n, q in enumerate(tracks)}
    return [{"from": round(g["from"], 2), "to": round(g["to"], 2), "kind": g["row"][0], "who": name.get(id(g["row"][1])), "low": g["row"][2] if isinstance(g["row"][2], str) else name.get(id(g["row"][2]))} for g in plan]
