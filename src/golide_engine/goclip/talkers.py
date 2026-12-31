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

import os
import shutil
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
HOLD = 2.0                       # seconds a talker keeps the frame at least


@dataclass
class Track:
    shot: int
    seen: list = field(default_factory=list)       # (time, x, y, height)
    stir: list = field(default_factory=list)       # (time, mouth movement less forehead movement)
    marks: tuple | None = None
    life: list = field(default_factory=list)       # how much the face moves at all
    room: tuple | None = None                      # his own window (a webcam, a call tile), or the part of the picture that is his: x, y, w, h
    window: bool = False                           # a real window with straight edges, not just his side of a table

    def at(self, t: float):
        near = min(self.seen, key=lambda s: abs(s[0] - t))
        return near if abs(near[0] - t) <= 1.0 else None

    @property
    def size(self) -> float:
        return sorted(s[3] for s in self.seen)[len(self.seen) // 2]


def _patch(grey, cx, cy, w, h):
    """His face as 96 x 96 greys."""
    import cv2
    if w < 12 or h < 12:
        return None
    m = np_float([[96 / w, 0, 48 - cx * 96 / w], [0, 96 / h, 48 - cy * 96 / h]])
    return cv2.warpAffine(grey, m, (96, 96), flags=cv2.INTER_AREA if h > 96 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype("float32")


def np_float(rows):
    import numpy as np
    return np.array(rows, np.float32)


def _mouth(was, now, marks) -> float:
    """How much the mouth itself changed. The whole head is laid over the one before first (moved, turned, nearer), read from the eyes and
    nose only: a nod, a laugh of the shoulders or a camera that shakes is not speech."""
    import cv2
    import numpy as np
    (mx, my), (ex, ey), _ = marks
    y0, y1 = int(max(4, (ey - .16) * 96)), int(min(92, (my - .13) * 96))                       # brows to under the nose
    m = np.float32([[1, 0, 0], [0, 1, 0]])
    mask = np.zeros((96, 96), np.uint8); mask[y0:y1, 12:84] = 255
    pts = cv2.goodFeaturesToTrack(was.astype(np.uint8), 40, .02, 5, mask=mask)
    if pts is not None and len(pts) >= 5:
        to, ok, _ = cv2.calcOpticalFlowPyrLK(was.astype(np.uint8), now.astype(np.uint8), pts, None, winSize=(15, 15), maxLevel=2)
        keep = ok.ravel() == 1
        if keep.sum() >= 5:
            got, _ = cv2.estimateAffinePartial2D(pts[keep], to[keep], ransacReprojThreshold=1.2)
            if got is not None and np.abs(got[:, 2]).max() < 24:
                m = got.astype(np.float32)
    over = cv2.warpAffine(was, m, (96, 96), borderMode=cv2.BORDER_REPLICATE)
    soft = [cv2.GaussianBlur(p, (0, 0), 1.5) for p in (over, now)]
    gap = np.abs(soft[1] - soft[0])
    part = lambda cx, cy, w, h: gap[int(max(0, (cy - h / 2) * 96)):int((cy + h / 2) * 96), int(max(0, (cx - w / 2) * 96)):int((cx + w / 2) * 96)]
    mouth, rest = part(mx, my + .02, .42, .22), part(ex, (ey + my) / 2 - .04, .5, .28)
    contrast = 12 + float(soft[1][int((my - .12) * 96):int((my + .14) * 96), 24:72].std())
    return max(0.0, float(mouth.mean() if mouth.size else 0) - 1.1 * float(rest.mean() if rest.size else 0)) / contrast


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
    cuts, live, shot, small_was, tiny_was, fresh, i = [0.0], [], 0, None, None, False, 0
    patches: dict[int, tuple] = {}
    heat, heats = np.zeros((36, 64), np.float32), []
    lines: dict[int, list] = {}
    while cap.grab():
        ok, frame = cap.retrieve()
        if not ok:
            break
        t = i / fps
        tiny = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_NEAREST).astype(np.float32).mean(axis=2)       # every frame, so a cut is found on its own frame
        cut = tiny_was is not None and (np.abs(tiny - tiny_was).mean() > 26 or (tiny.std() > 4 and np.corrcoef(tiny.ravel(), tiny_was.ravel())[0, 1] < 0.5))
        tiny_was = tiny
        if cut:
            cuts.append(t); shot += 1; live = []; patches = {}; small_was = None; fresh = True       # the source cut to another picture
        if i % stir and i % look and not fresh:
            i += 1
            continue
        grey = cv2.cvtColor(cv2.resize(frame, (dw, dh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        small = cv2.resize(grey, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32)
        if small_was is not None:
            moved = np.abs(small - small_was)
            heat = heat * .97 + np.clip(moved - 3, 0, 40)
        small_was = small
        if i % look == 0 or fresh:
            fresh = False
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
                bw, bh = f[2] * 1.1, f[3] * 1.1
                if q.marks and abs(q.marks[2][0] - (f[0] + f[2] / 2)) + abs(q.marks[2][1] - (f[1] + f[3] / 2)) < .10 * f[3] and abs(q.marks[2][3] / bh - 1) < .12:
                    pass                               # the window stands still while he does: a window that jumps looks like movement
                else:
                    cx_, cy_ = f[0] + f[2] / 2, f[1] + f[3] / 2
                    q.marks = ((mouth[0] - cx_) / bw + .5, (mouth[1] - cy_) / bh + .5), ((eyes[0] - cx_) / bw + .5, (eyes[1] - cy_) / bh + .5), (cx_, cy_, bw, bh)
                    patches.pop(id(q), None)
            heats.append((t, heat.copy()))
            if i % (look * 5) == 0 and len(lines.setdefault(shot, [])) < 14:
                flat = cv2.resize(grey, (640, round(640 * h / w)), interpolation=cv2.INTER_AREA).astype(np.int16)
                lines[shot].append((np.abs(np.diff(flat, axis=1)).clip(0, 255).astype(np.uint8), np.abs(np.diff(flat, axis=0)).clip(0, 255).astype(np.uint8)))
        for q in live:
            if t - q.seen[-1][0] > 0.5:
                continue
            now = _patch(grey, q.marks[2][0], q.marks[2][1], q.marks[2][2], q.marks[2][3])
            was = patches.get(id(q))
            if was is not None and now is not None:
                q.life.append(float(np.abs(now - was).mean()) / 10)
                q.stir.append((t, _mouth(was, now, q.marks)))
            patches[id(q)] = now
        i += 1
    cap.release()
    tracks = [q for q in tracks if len(q.seen) >= 3]
    alive = [q for q in tracks if q.life and np.percentile(q.life, 80) > 0.06]        # a face in a photo or on a page never moves
    tracks = alive or tracks
    rooms(tracks, lines, w, h)
    return tracks, cuts, heats, info


def rooms(tracks: list[Track], lines: dict, w: int, h: int) -> None:
    """Whose part of the picture is whose. A webcam or a call tile has straight edges that never move: its frame ends there, so no neighbour
    shows in it. People at one table share the picture: each one's part ends halfway to the next."""
    import numpy as np
    k = 640 / w
    for q in tracks:
        x, y, fh = (sorted(s[j] for s in q.seen)[len(q.seen) // 2] for j in (1, 2, 3))
        got = lines.get(q.shot) or []
        if len(got) >= 2:
            gx, gy = (np.median(np.stack([g[j] for g in got]), axis=0) > 7 for j in (0, 1))
            X, Y, F = x * k, y * k, fh * k

            def out(grid, start, stop, a, b):
                """The straight lines outward from him, nearest first."""
                found = []
                for c in range(int(start), int(stop), 1 if stop > start else -1):
                    near = grid[max(0, c - 1):c + 2, int(max(0, a)):int(b) + 1].any(axis=0)
                    if near.size and near.mean() > 0.85:
                        if not found or abs(found[-1] - c - 1) > 3:
                            found.append(c + 1)
                return found
            H, W = gy.shape[0] + 1, gx.shape[1] + 1
            top = out(gy, max(0, Y - .55 * F), 0, X - .7 * F, X + .7 * F)
            low = out(gy, min(H - 2, Y + .75 * F), H - 1, X - .7 * F, X + .7 * F)
            left = out(gx.T, max(0, X - .6 * F), 0, Y - .5 * F, Y + .8 * F)
            right = out(gx.T, min(W - 2, X + .6 * F), W - 1, Y - .5 * F, Y + .8 * F)
            # the smallest window that still holds a head with its shoulders: a shelf or a microphone beside a face is no border
            near = lambda a, b, end, least: min(((v - u, u, v) for u in [*a, None] for v in [*b, None] for u, v in [(u or 0, v or end)] if v - u >= least), default=(0, 0, end))[1:]
            (x0, x1), (y0, y1) = near(left, right, W, 2.3 * F), near(top, low, H, 1.8 * F)
            left, right, top, low = x0 or None, x1 if x1 < W else None, y0 or None, y1 if y1 < H else None
            whole = lambda grid, c, a, b: c is None or grid[max(0, c - 2):c + 2, int(a):int(b)].any(axis=0).mean() > .7
            ends = sum(v is not None for v in (top, low, left, right))
            true = whole(gx.T, left, y0, y1) and whole(gx.T, right, y0, y1) and whole(gy, top, x0, x1) and whole(gy, low, x0, x1)
            if ends >= 2 and (left or right) and (top or low) and true and (x1 - x0) * (y1 - y0) < .55 * W * H and x1 - x0 > 1.2 * F and y1 - y0 > 1.2 * F:
                q.room, q.window = ((x0 + 2) / k, (y0 + 2) / k, (x1 - x0 - 4) / k, (y1 - y0 - 4) / k), True
    mid = lambda q: tuple(float(np.median([s[j] for s in q.seen])) for j in (1, 2))
    for shot in {q.shot for q in tracks}:                   # the tiles of a call are all one size, in a row or a column: one well read window gives the others theirs
        got = [q for q in tracks if q.shot == shot and len(q.seen) >= 5]
        read = [q for q in got if q.window and .6 < q.room[2] / q.room[3] < 2]        # a stripe across the picture is nobody's window
        for along, across in ((1, 0), (0, 1)):              # a column, a row
            line = max(([o for o in got if abs(mid(o)[across] - mid(q)[across]) < .45 * q.room[2 + across]] for q in read), key=len, default=[])
            at = sorted(mid(q)[along] for q in line)
            if len(line) < 2:
                continue
            pitch = min(b - a for a, b in zip(at, at[1:]))
            pitch = float(np.median([b - a for a, b in zip(at, at[1:]) if b - a < 1.5 * pitch]))
            true = [q for q in line if q.window and .8 * pitch <= q.room[2 + along] <= 1.02 * pitch and .6 < q.room[2] / q.room[3] < 2]
            if not true:
                continue
            ref = true[0]
            edges = lines.get(shot) or []
            if len(edges) >= 2:                             # faces sit higher or lower in their tiles: the step is read from the tiles' own edges
                e = np.median(np.stack([g[1 - along] for g in edges]), axis=0) > 7
                e = e if along else e.T
                a, b = (int(v * k) for v in (ref.room[across], ref.room[across] + ref.room[2 + across]))
                count = [round((mid(q)[along] - mid(ref)[along]) / pitch) for q in line if q is not ref]
                size, first = ref.room[2 + along], ref.room[along]

                def seen(p):
                    total = 0.0
                    for n in count:
                        for edge in (first + n * p, first + n * p + size):
                            c = int(round(edge * k))
                            total += float(e[max(0, c - 2):c + 2, a:b].any(axis=0).mean()) if 2 < c < len(e) - 2 else 0.0
                    return total
                marks = [(seen(size * f), size * f) for f in np.arange(1.0, 1.16, .005)]
                best = [p for m, p in marks if m > max(m for m, _ in marks) - .05]
                pitch = best[len(best) // 2]                # the middle of what fits best
            for q in line:
                if q not in true:
                    steps = round((mid(q)[along] - mid(ref)[along]) / pitch) * pitch           # whole tiles away
                    room = list(ref.room); room[along] = min(max(0, room[along] + steps), (w, h)[along] - room[2 + along])
                    q.room, q.window = tuple(room), True
            break
    for q in tracks:
        if q.room:
            continue
        x, y, fh = (sorted(s[j] for s in q.seen)[len(q.seen) // 2] for j in (1, 2, 3))
        x0, x1 = 0.0, float(w)
        for o in tracks:
            if o is q or o.shot != q.shot or o.size < .4 * q.size:
                continue
            ox, oy = (sorted(s[j] for s in o.seen)[len(o.seen) // 2] for j in (1, 2))
            if abs(ox - x) < 1.2 * fh or abs(oy - y) > 2.5 * fh:
                continue
            if ox < x:
                x0 = max(x0, (ox + x) / 2)
            else:
                x1 = min(x1, (ox + x) / 2)
        q.room = (x0, 0.0, x1 - x0, float(h))


def free_part(windows: list, w: int, h: int):
    """The biggest part of the picture no webcam stands on: the film, the game, the shared page. None when it is under a third of it."""
    import numpy as np
    taken = np.zeros((36, 64), bool)
    for x, y, bw, bh in windows:
        taken[int(y / h * 36 + .3):int(np.ceil((y + bh) / h * 36 - .3)), int(x / w * 64 + .3):int(np.ceil((x + bw) / w * 64 - .3))] = True
    best, tall = (0, None), np.zeros(64, int)
    for r in range(36):
        tall = np.where(taken[r], 0, tall + 1)
        for a in range(64):
            low = tall[a]
            for b in range(a, 64):
                low = min(low, tall[b])
                if not low:
                    break
                if low * (b - a + 1) > best[0]:
                    best = (low * (b - a + 1), (a, r - low + 1, b + 1, r + 1))
    if best[0] < .33 * 64 * 36:
        return None
    a, b, c, d = best[1]
    return a / 64 * w, b / 36 * h, (c - a) / 64 * w, (d - b) / 36 * h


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


def shot_at(cuts: list[float], t: float) -> int:
    return sum(1 for x in cuts if x <= t + .1) - 1


def talker_at(tracks: list[Track], loud: list[float], length: float, cuts: list[float], step: float = 0.2) -> list[Track | None]:
    """The one who talks, every 0.2 s: his mouth moves while there is a voice. He keeps the frame until another is clearly the one."""
    import numpy as np
    n = int(length / step) + 1
    marks = np.zeros((len(tracks), n), np.float32)
    for r, q in enumerate(tracks):
        usual = float(np.median([v for _, v in q.stir])) if q.stir else 0.0
        still = float(np.percentile([v for _, v in q.stir], 25)) if q.stir else 0.0        # a noisy webcam flickers all the time: that is not speech
        total, count = np.zeros(n), np.zeros(n)
        for t, v in q.stir:
            c = int(t / step)
            if c < n:
                voice = loud[min(len(loud) - 1, int(t / 0.1))]
                total[c] += max(0.0, v - still) * (0.25 + voice); count[c] += 1
        row = np.divide(total, np.maximum(count, 1))
        beat = np.array([np.mean(loud[c * 2:c * 2 + 2] or [0.0]) for c in range(n)])       # his mouth goes with the voice: open on the loud, shut in the pause
        for c in range(n):
            a, b = max(0, c - 8), min(n, c + 9)
            if b - a > 8 and row[a:b].std() > 1e-6 and beat[a:b].std() > 1e-3:
                total[c] = 0.6 + 0.9 * max(0.0, float(np.corrcoef(row[a:b], beat[a:b])[0, 1]))
            else:
                total[c] = 0.6
        row = row * total
        row = np.convolve(row, np.hanning(9) / np.hanning(9).sum(), mode="same")      # about 0.8 s each way
        here = np.zeros(n, bool)
        for s in q.seen:
            c = int(s[0] / step); here[max(0, c - 2):c + 3] = True
        here &= np.array([shot_at(cuts, c * step) == q.shot for c in range(n)])           # nobody is seen before or after his own shot
        weigh = 0.15 if not q.window and any(o.window and o.shot == q.shot for o in tracks) else 1.0      # a face in the film is not the one who watches it
        marks[r] = weigh * np.where(here, row + 0.15 * usual + 1e-4 * q.size / 100, 0)
    out: list[Track | None] = []
    now, since = None, 0.0
    for c in range(n):
        best = int(np.argmax(marks[:, c])) if len(tracks) else -1
        if best < 0 or marks[best, c] <= 0:
            now = None
        elif now is None or marks[now, c] <= 0:
            now, since = best, c * step
        elif best != now and c * step - since >= HOLD:
            ahead = marks[:, c:c + int(1.4 / step)].mean(axis=1)
            if ahead[best] > 1.5 * ahead[now]:
                now, since = best, c * step
        out.append(tracks[now] if now is not None else None)
    return out


def _box(cx, cy, bw, bh, w, h):
    bw, bh = min(bw, w), min(bh, h)
    return (float(min(max(cx - bw / 2, 0), w - bw)), float(min(max(cy - bh / 2, 0), h - bh)), float(bw), float(bh))


def head(face, panel, room):
    """The talker in his frame: head in the upper half, shoulders in, never tighter than the picture can carry."""
    _, x, y, fh = face
    rx, ry, rw, rh = room
    bh = min(rh, 2.7 * fh); bw = bh * panel[2] / panel[3]
    if bw > rw:
        bw = rw; bh = bw * panel[3] / panel[2]
    bx, by, bw, bh = _box(x - rx, y - ry + 0.20 * bh, bw, bh, rw, rh)
    return bx + rx, by + ry, bw, bh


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
        shot = shot_at(cuts, t)
        faces = [(q, q.at(t)) for q in tracks if q.shot == shot and q.at(t)]
        q = talking[c]
        if not faces or q is None:
            rows.append(("wide", None, None)); continue
        others = [(o, s) for o, s in faces if o is not q]
        size = q.size / h
        heat = min(heats, key=lambda e: abs(e[0] - t))[1] if heats else np.zeros((36, 64), np.float32)
        screen = attention(heat, [s for _, s in faces], q, w, h) if size < FULL else None
        windows = [o.room for o, _ in faces if o.window]
        shared = free_part(windows, w, h) if q.window else None
        if shared:
            rows.append(("two", q, "shared"))
        elif screen:
            rows.append(("two", q, "screen"))
        elif others and max(o.size for o, _ in others) > 0.4 * q.size:
            last = [talking[j] for j in range(c, max(-1, c - 60), -1) if talking[j] is not None and talking[j] is not q and talking[j].shot == shot]
            pick = last[0] if last else max(others, key=lambda e: e[0].size)[0]
            rows.append(("two", q, pick))
        elif size < 0.14:
            rows.append(("two", q, "all"))                 # one small person in a wide picture: he, and the picture he stands in
        else:
            rows.append(("one", q, None))
    c = 0
    while c < n:                                            # while he talks in one shot, what stands below him stays the same
        z = c
        while z < n and rows[z][1] is rows[c][1] and rows[z][0] == rows[c][0] and shot_at(cuts, z * step) == shot_at(cuts, c * step):
            z += 1
        lows = [r[2] for r in rows[c:z]]
        most = max(lows, key=lambda v: sum(v is o for o in lows))
        rows[c:z] = [(r[0], r[1], most) for r in rows[c:z]]; c = z
    out: list[dict] = []
    for c, row in enumerate(rows):
        t = c * step
        shot = shot_at(cuts, t); new_shot = c > 0 and shot != shot_at(cuts, t - step)
        if out and not new_shot and out[-1]["row"][0] == row[0] and out[-1]["row"][1] is row[1] and (out[-1]["row"][2] is row[2] or out[-1]["row"][2] == row[2]):
            out[-1]["to"] = t + step
        elif out and not new_shot and (t - out[-1]["from"] < HOLD or not any(r[0] == row[0] and r[1] is row[1] for r in rows[c + 1:c + 4])):
            out[-1]["to"] = t + step                       # a blink is not a change
        else:
            out.append({"from": cuts[shot] if new_shot else t, "to": t + step, "row": row})
    out[-1]["to"] = length
    for a, b in zip(out, out[1:]):
        a["to"] = b["from"]
    screens = {}
    for g in out:
        if g["row"][2] == "shared":                         # everything beside the webcams
            t = (g["from"] + g["to"]) / 2
            x, y, bw, bh = free_part([q.room for q in tracks if q.window and q.at(t)], w, h) or free_part([g["row"][1].room], w, h) or (0, 0, w, h)
            aspect = LOW[2] / LOW[3]
            tw, th = min(bw, bh * aspect), min(bh, bw / aspect)
            g["screen"] = (x + (bw - tw) / 2, y + (bh - th) / 2, tw, th)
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


def read(segment: Path) -> dict:
    """Who is in the picture, who talks, where it moves: read once, used by the frames and by the shared screen (stage.py)."""
    tracks, cuts, heats, info = follow(segment)
    return {"tracks": tracks, "cuts": cuts, "heats": heats, "info": info, "talking": talker_at(tracks, loudness(segment), info["duration"], cuts)}


def frame(segment: Path, out: Path, source: Path | None = None, start: float = 0.0, seen: dict | None = None, cards: bool = True) -> list[dict]:
    """The clean 9:16 copy with one or two frames in it, and when which stands. The glow is the library's (the customer's colour)."""
    import cv2
    import numpy as np
    seen = seen or read(segment)
    tracks, cuts, heats, info, talking = (seen[k] for k in ("tracks", "cuts", "heats", "info", "talking"))
    w, h, fps, length = int(info["width"]), int(info["height"]), info["fps"], info["duration"]
    if not os.getenv("GOCLIP_TASK_TOKEN"):
        print("ROOMS", [(n, q.shot, len(q.seen), round(q.size), q.window, [round(v) for v in q.room]) for n, q in enumerate(tracks)], "CUTS", [round(c, 2) for c in cuts], flush=True)
    plan = direct(tracks, cuts, heats, talking, w, h, length)
    if not cards:                                        # Starter: the picture follows who talks; the second card is Pro's
        if any(g["row"][0] == "two" and isinstance(g["row"][2], str) for g in plan):
            return []                                    # a screen he talks about would be cut away: the ordinary crop keeps it
        plan = [{**g, "row": ("one", g["row"][1], None)} if g["row"][0] == "two" else g for g in plan]
    if cards and source and not any(g["row"][0] == "two" for g in plan):                  # one man on each camera: the other one is looked for in the video itself
        from . import listener
        try:
            plan = listener.lay(plan, listener.find(source, start, length, out.with_name(out.stem + "-looks")), length)
        except Exception as error:  # noqa: BLE001 - he alone is a good clip too
            print('{"listener": "not used", "error": %r}' % str(error)[:200], flush=True)
    step = 0.1
    for g in plan:
        ts = np.arange(g["from"], g["to"] + step, step)
        kind, q, low = g["row"]
        where = lambda who, t: who.at(t) or min(who.seen, key=lambda s: abs(s[0] - t))
        if kind == "one":
            cw = h * OUT_W / OUT_H
            g["a"] = _ease([_box(where(q, t)[1], h / 2, cw, h, w, h) for t in ts], 0.06 * cw)
        elif kind == "two":
            g["a"] = _ease([head(where(q, t), TOP, q.room) for t in ts], 0.10 * q.size)
            if low in ("screen", "shared"):
                g["b"] = [g["screen"]] * len(ts)
            elif low == "listener":
                m = g["moment"]; g["b"] = [head(m["face"], LOW, m["room"])] * len(ts)
            elif low == "all":
                g["b"] = [_box(w / 2, h / 2, h * LOW[2] / LOW[3], h, w, h)] * len(ts)
            else:
                g["b"] = _ease([head(where(low, t), LOW, low.room) for t in ts], 0.10 * low.size)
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
                other = picture
                if g["row"][2] == "listener":
                    g["reel"] = g.get("reel") or listener.Reel(g["moment"])
                    other = g["reel"].at(t - g["from"])
                for panel, path, shown in ((TOP, g["a"], picture), (LOW, g["b"], other)):
                    grown = shown.shape[0] / g["moment"]["tall"] if shown is not picture else 1.0          # the repaired picture is bigger than the one he was read on
                    _set(canvas, cut(shown, tuple(v * grown for v in path[j]), panel[2:]), panel, corner)
            else:
                ph = round(h * OUT_W / w); canvas[420:420 + ph] = cv2.resize(picture, (OUT_W, ph), interpolation=cv2.INTER_AREA)
        sink.stdin.write(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).tobytes()); i += 1
    cap.release(); sink.stdin.close(); shutil.rmtree(out.with_name(out.stem + "-looks"), ignore_errors=True)
    if sink.wait():
        raise RuntimeError("the framed clip failed to encode")
    name = {id(q): n for n, q in enumerate(tracks)}
    return [{"from": round(g["from"], 2), "to": round(g["to"], 2), "kind": g["row"][0], "who": name.get(id(g["row"][1])), "low": g["row"][2] if isinstance(g["row"][2], str) else name.get(id(g["row"][2]))} for g in plan]
