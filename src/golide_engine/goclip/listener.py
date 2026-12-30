"""The other man (owner 2026-12-30, David's podcast: two cameras, one man on each, so the two cards never stood).

A podcast that cuts between its cameras never has both men in one picture. While one talks full frame, the other is looked for in the same
video, a few minutes round the clip: moments where HE is filmed and his mouth is still, so he listens. They go in the lower card, silent,
each moment once and never a man who talks without a voice. No such moment: no two cards.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

AROUND = 720.0                   # seconds looked through on each side of the clip
SLOW = 0.8                       # a listener is shown a little slower, so a short look carries a sentence
LEAST = 1.5                      # seconds of a still mouth worth showing
SHARE = 0.45                     # at most this much of a clip stands in two cards
TINY = (64, 36)


def scan(source: Path, start: float, length: float, fps: float = 4.0):
    """The video small and grey, 4 pictures a second."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", str(source), "-an", "-vf", f"fps={fps:g},scale={TINY[0]}:{TINY[1]}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    size = TINY[0] * TINY[1]
    return np.frombuffer(raw[:len(raw) // size * size], np.uint8).reshape(-1, size).astype(np.float32)


def like(a, b) -> float:
    import numpy as np
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 2 and b.std() > 2 else 0.0


def shots(small, start: float, fps: float = 4.0) -> list[dict]:
    """The stretches between the cuts, in the video's own seconds."""
    import numpy as np
    out, a = [], 0
    for i in range(1, len(small) + 1):
        if i == len(small) or like(small[i], small[i - 1]) < .8:
            if i - a >= 2:
                out.append({"from": start + a / fps, "to": start + i / fps, "look": np.median(small[a:i], axis=0)})
            a = i
    return out


def cameras(found: list[dict]) -> list[list[dict]]:
    """Shots of one camera together, the most used camera first."""
    cams: list[list[dict]] = []
    for s in found:
        cam = max(cams, key=lambda c: like(c[0]["look"], s["look"]), default=None)
        if cam is not None and like(cam[0]["look"], s["look"]) > .82:
            cam.append(s)
        else:
            cams.append([s])
    return sorted(cams, key=lambda c: -sum(s["to"] - s["from"] for s in c))


def still(stir: list, talk: float, begin: float, end: float) -> list[tuple[float, float]]:
    """Where his mouth rests: (from, to) within the piece. `talk` is how much it moves when he speaks."""
    import numpy as np
    if not stir:
        return []
    ts, vs = np.array([t for t, _ in stir]), np.array([v for _, v in stir])
    out, a = [], None
    for t in np.arange(begin, end, 0.1):
        near = vs[np.abs(ts - t) <= .35]
        rests = len(near) >= 4 and near.mean() < .45 * talk
        if rests and a is None:
            a = t
        if a is not None and (not rests or t + .1 >= end):
            if t - a >= LEAST:
                out.append((round(float(a) + .1, 2), round(float(t) - .1, 2)))
            a = None
    return out


def places(length: float, talks: list[tuple[float, float]], moments: list[float]) -> list[tuple[float, float, int]]:
    """Which moment stands when: (from, to, index), the longest moments used, spread over the clip, his face alone in between."""
    order, free, out = sorted(range(len(moments)), key=lambda i: -moments[i]), SHARE * length, []
    spots = [(a + 1.5, z - .6) for a, z in talks if z - a >= 4.0]                # he is seen alone first
    for i in order:
        need = min(moments[i] / SLOW, 6.0)
        best = None
        for a, z in spots:
            if z - a < need or need > free:
                continue
            for at in (a, (a + z - need) / 2, z - need):                          # as far from the others as it goes
                gap = min([min(abs(at - e), abs(s - (at + need))) for s, e, _ in out], default=at + 1)
                if best is None or gap > best[0]:
                    best = (gap, at)
        if best is None or out and best[0] < 2.5:
            continue
        at = round(best[1], 2); out.append((at, round(at + need, 2), i)); free -= need
        spots = [p for a, z in spots for p in ((a, min(z, at - 2.5)), (max(a, at + need + 2.5), z)) if p[1] - p[0] > 1.8]
    return sorted(out)


def find(source: Path, start: float, length: float, folder: Path) -> list[dict]:
    """The listener's moments, longest first: [{file, face: (x, y, height), room, seconds}], empty when nobody else is filmed alone."""
    import numpy as np

    from .talkers import follow
    begin = max(0.0, start - AROUND)
    small = scan(source, begin, start - begin + length + AROUND)
    found = shots(small, begin)
    inside = [s for s in found if s["to"] > start and s["from"] < start + length]
    if not inside:
        return []
    mine = max(cameras(inside), key=lambda c: sum(min(s["to"], start + length) - max(s["from"], start) for s in c))[0]["look"]
    others = [c for c in cameras(found) if like(c[0]["look"], mine) < .82 and sum(s["to"] - s["from"] for s in c) >= 8]
    folder.mkdir(parents=True, exist_ok=True)
    for n, cam in enumerate(others[:3]):
        # his nearest shots, short ones first: a short look at him is mostly a look at who listens
        spent, reads = 0.0, []
        for s in sorted(cam, key=lambda s: (s["to"] - s["from"] > 8, abs(s["from"] - start))):
            a, z = s["from"] + .3, min(s["to"] - .3, s["from"] + 25)              # clear of the cut, whose exact picture the small scan does not know
            if z - a < LEAST or spent > 150:
                continue
            piece = folder / f"look-{n}-{len(reads)}.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.2f}", "-t", f"{z - a:.2f}", "-i", str(source), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", str(piece)], check=True)
            tracks, cuts, _, info = follow(piece)
            if len(cuts) == 1 and len(tracks) == 1 and tracks[0].size > .14 * info["height"] and len(tracks[0].seen) * .2 > .7 * (z - a):
                tall = info["height"]; reads.append((piece, tracks[0], z - a)); spent += z - a
        rates = [v for _, q, _ in reads for _, v in q.stir]
        if len(reads) < 2 or len(rates) < 60:
            continue
        # how much his mouth moves when he does talk: the upper half of all his half-seconds
        talk = float(np.percentile([np.mean([v for t, v in q.stir if abs(t - m) <= .35] or [0]) for _, q, long in reads for m in np.arange(.4, long - .3, .4)], 75))
        out = []
        for piece, q, long in reads:
            for a, z in still(q.stir, talk, .1, long):
                x, y, fh = (float(np.median([s[j] for s in q.seen if a - .3 <= s[0] <= z + .3] or [s[j] for s in q.seen])) for j in (1, 2, 3))
                out.append({"file": piece, "from": a, "seconds": z - a, "face": (0.0, x, y, fh), "room": q.room, "tall": tall})
        print(json.dumps({"listener": len(out), "seconds": round(sum(m["seconds"] for m in out), 1), "shots_read": len(reads)}), flush=True)
        if out:
            return sorted(out, key=lambda m: -m["seconds"])[:8]
    return []


def lay(plan: list[dict], moments: list[dict], length: float) -> list[dict]:
    """The frames with the listener under the talker where he fits."""
    talks: list[list[float]] = []
    for g in plan:
        if g["row"][0] == "one":
            talks.append([g["from"], g["to"]])
    out = list(plan)
    for a, z, i in places(length, [tuple(t) for t in talks], [m["seconds"] for m in moments]):
        k = next(k for k, g in enumerate(out) if g["row"][0] == "one" and g["from"] <= a and z <= g["to"])
        g = out[k]
        out[k:k + 1] = [{**g, "to": a}, {"from": a, "to": z, "row": ("two", g["row"][1], "listener"), "moment": moments[i]}, {**g, "from": z}]
    return [g for g in out if g["to"] - g["from"] > .04]


class Reel:
    """The pictures of one moment, asked for by time."""
    zero = False

    def __init__(self, moment: dict):
        import cv2

        from .clip import probe
        from .light import light
        piece = self.repaired(moment); lit = piece.with_name(piece.stem + "-lit.mp4")
        try:
            piece = lit if lit.exists() or light(piece, lit) else piece          # the same correction the clip had
        except Exception:  # noqa: BLE001 - as it was filmed
            pass
        self.cap, self.fps = cv2.VideoCapture(str(piece)), probe(piece)["fps"]
        self.first, self.n, self.now = 0.0 if self.zero else moment["from"], -1, None

    def repaired(self, moment: dict) -> Path:
        """Only the seconds that are shown, from a low source made sharp; its times then start at 0."""
        from .sharp import sharpen
        piece = moment["file"]
        short, better = (piece.with_name(f"{piece.stem}-{moment['from']:.1f}{end}.mp4") for end in ("", "-sharp"))
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(moment["from"]), "-t", str(moment["seconds"] + .3), "-i", str(piece), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", str(short)], check=True)
            if not sharpen(short, better):
                return piece
        except Exception:  # noqa: BLE001 - as it was filmed
            return piece
        self.zero = True
        return better

    def at(self, t: float):
        want = int((self.first + t * SLOW) * self.fps)
        while self.n < want:
            ok, picture = self.cap.read()
            if not ok:
                break
            self.now, self.n = picture, self.n + 1
        return self.now
