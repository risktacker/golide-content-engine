"""GoClip's library edit (owner 2026-12-26: "beat Opus Clip in edit"). Every customer's clip gets it since 2026-12-27.

The reading, and the rules that keep only what the speaker really says, are auto_edit's. What is new is what stands on those words:
a finished shot of `remotion/library/`, picked by plain rules from `catalog.json` (what it can show, how long it needs, where his face
must be, how many words it holds). No model chooses or writes a shot, so the same clip always gets the same edit.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import auto_edit as A

ROOT = A.ROOT
CATALOG = {k: v for k, v in json.loads((ROOT / "remotion/library/catalog.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
PRO = ("pro", "studio")
WEAK = set("know say says said mean means want make makes take tell because then even again what that's thats there theres here about think little lot basically honestly really actually like not all some thing things stuff kind got get going have has had would could should will can cant "
           "then than when where which who why how also even still much many more most been being them their our from into over out off up down one because yeah okay well im its dont didnt".split())
QUIET = 5.0                          # seconds without a shot of the library before one of his own lines gets one
HIDES = {"tiles", "drum", "climb", "bars", "outline", "wordmask", "slam", "nummask", "needle", "dots", "spotlight", "snap", "flashphoto", "versusslam", "shove"}      # these cover him: they stand in the lower card
HIT = 0.6                            # crash: seconds from the start of the scene to the hit (18 frames)


def kinds_of(b: dict) -> list[str]:
    """What a block is in the catalogue's words."""
    if b["type"] == "number":
        percent = str(b.get("suffix") or "").startswith("%") and 0 < b["value"] <= 100
        return ["percent", "number"] if percent else ["number"]
    if b["type"] == "picture":
        return ["logo"] if b.get("mark") else ["photo"]
    return [b["type"]]


def may(name: str, plan: str) -> bool:
    """Free has the small set, Starter the working ones, Pro all of them and its own (owner 2026-12-26: "we need to have a notable difference")."""
    shot = CATALOG[name]
    return bool(shot.get("free")) if plan == "free" else plan in PRO or not shot.get("pro")


def fits(name: str, b: dict, seconds: float, face: dict | None) -> bool:
    shot = CATALOG[name]
    if face and face["h"] > shot.get("max", 9999):
        return False                                     # a face this close leaves no room for it
    if not set(shot["kinds"]) & set(kinds_of(b)) or seconds + 0.02 < shot["least"]:
        return False
    if shot.get("needs") == "face" and not face:
        return False
    if "face" in shot and not (shot["face"][0] <= face["y"] <= shot["face"][1] and face["h"] <= shot["face"][2]):
        return False
    if b["type"] == "phrase" and len(b["items"]) > shot.get("words", 99):
        return False
    return b["type"] != "number" or b["value"] >= shot.get("over", 0)


def pick(b: dict, seconds: float, face: dict | None, used: list[str], turn: int, plan: str = "pro") -> str | None:
    """The shot for a block: one this clip has not shown, else the one shown longest ago; never the last one again."""
    can = [n for n in CATALOG if may(n, plan) and fits(n, b, seconds, face)]
    if not can:
        return None
    first = [n for n in can if CATALOG[n]["kinds"][0] == kinds_of(b)[0]] or can
    fresh = [n for n in first if n not in used] or [n for n in can if n not in used]
    if fresh:
        return fresh[turn % len(fresh)]
    left = [n for n in can if n != used[-1]] or can
    return max(left, key=lambda n: used[::-1].index(n))


def faces(clip: Path, step: float = 0.4) -> list[tuple[float, tuple | None]]:
    """His face through the clip. Read per scene, never once for the clip: a creator's video goes from him to the product and back."""
    from .clip import all_faces, probe
    return [(i * step, max(f, key=lambda q: q[2]) if f else None) for i, f in enumerate(all_faces(clip, probe(clip), step))]


def face_in(track: list, a: float, z: float, share: float = 0.6) -> dict | None:
    """Where his face stands from a to z; None when he is not the picture there, or it jumps about."""
    here = [f for t, f in track if a - 0.2 <= t <= z + 0.2]
    seen = [f for f in here if f and f[2] >= 150]
    if not here or len(seen) < share * len(here):
        return None
    mid = lambda k: sorted(f[k] for f in seen)[len(seen) // 2]
    face = {"x": round(mid(0)), "y": round(mid(1)), "h": round(mid(2))}
    near = sum(abs(f[0] - face["x"]) + abs(f[1] - face["y"]) < 0.8 * face["h"] for f in seen)
    return face if near >= 0.75 * len(seen) else None


def path_in(track: list, a: float, z: float, face: dict | None) -> list | None:
    """His face through a scene as [second, x, y], eased like a camera operator: still for small moves, after him for real ones."""
    if not face:
        return None
    from .clip import _camera
    seen = [(t, f) for t, f in track if a - 0.4 <= t <= z + 0.4 and f and f[2] >= 150 and abs(f[0] - face["x"]) + abs(f[1] - face["y"]) < 0.9 * face["h"]]
    if len(seen) < 3:
        return None
    xs, ys = _camera([f[0] for _, f in seen], 700), _camera([f[1] for _, f in seen], 900)
    return [[round(t, 2), round(x), round(y)] for (t, _), x, y in zip(seen, xs, ys)]


def captions_pro(words: list[dict], length: float, loud: list[float]) -> list[dict]:
    """Pro's captions: 2 to 5 words the way he says them, one of them the word that carries the line (a name, a figure, the hardest)."""
    from .clip import clean_word
    groups: list[list[int]] = []
    for i, w in enumerate(words):
        g = groups[-1] if groups else None
        if g and len(g) < 4 and w["start"] - words[g[-1]]["end"] < 0.5 and not re.search(r"[.!?,;:]$", words[g[-1]]["text"]) and sum(len(words[j]["text"]) + 1 for j in g) + len(w["text"]) <= 19:
            g.append(i)
        else:
            groups.append([i])
    out = []
    for n, g in enumerate(groups):
        def weight(i: int) -> float:
            text = words[i]["text"]
            bare = A.bare(text)
            if not bare or bare in A.SMALL or bare in WEAK or len(bare) < 3 and not bare.isdigit():
                return -1
            return min(loud[i], 2.0) + 0.09 * min(len(bare), 9) + (0.8 if any(c.isdigit() for c in text) else 0.5 if text[0].isupper() and i and not re.search(r"[.!?]$", words[i - 1]["text"]) else 0)
        best = max(g, key=weight)
        end = min(words[groups[n + 1][0]]["start"] if n + 1 < len(groups) else length, words[g[-1]]["end"] + 0.6)
        out.append({"from": words[g[0]]["start"], "to": round(max(end, words[g[0]]["start"] + 0.05), 3), "size": 0,
                    "words": [{"text": clean_word(words[i]["text"]).rstrip(",.;:"), "at": words[i]["start"], **({"key": True} if i == best and weight(best) > 0 else {})} for i in g]})
    return out


def whole_range(b: dict, words: list[dict]) -> dict:
    """"55 to 60 degrees" is shown as 55\u201360, never as 60: half a range is a wrong figure."""
    at = min(range(len(words)), key=lambda i: abs(words[i]["start"] - b["items"][0]["at"]))
    before = A.number_said(words, at - 2) if at >= 2 and A.bare(words[at - 1]["text"]) == "to" else None
    if not before or before["value"] >= b["value"] or (at >= 3 and A.bare(words[at - 3]["text"]) == "from"):
        return b                                         # "from 99 to 349" is a change, not a range
    low = f"{before['value']:,.{before.get('decimals') or 0}f}"
    return {**b, "prefix": f"{b.get('prefix') or ''}{low}\u2013", "items": [{**b["items"][0], "at": round(words[at - 2]["start"], 3)}]}


def whole_line(b: dict, words: list[dict]) -> dict | None:
    """A line of his is shown to its end: the reading sometimes stops in the middle ("not all the weight has to be in the part")."""
    first = min(range(len(words)), key=lambda i: abs(words[i]["start"] - b["items"][0]["at"]))
    last = first + len(b["items"]) - 1
    while last < len(words) - 1 and not re.search(r"[.!?,;:]$", words[last]["text"]):
        last += 1
    if last - first + 1 == len(b["items"]):
        return b
    if last - first + 1 > 12:
        return None
    return A.block_from({"type": "phrase", "quote": " ".join(w["text"] for w in words[first:last + 1])}, words, Path("."), 0)


def own_lines(blocks: list[dict], words: list[dict], loud: list[float], length: float, track: list, first: float = A.HOOK_FREE) -> list[dict]:
    """A stretch over QUIET seconds with nothing on it takes one of his own lines: a whole clause of 3 to 11 words, the one he says
    hardest, that a shot can hold. A line that means something else on its own is left out (auto_edit.turned)."""
    lines, a = [], 0
    for i, w in enumerate(words):
        if not re.search(r"[.,!?;:]$", w["text"]):
            continue
        if 3 <= i - a + 1 <= 11 and w["end"] - words[a]["start"] >= 0.8 and not A.turned(words, a, i) and len([1 for x in words[a:i + 1] if A.bare(x["text"]) not in A.SMALL]) >= 2:
            b = A.block_from({"type": "phrase", "quote": " ".join(x["text"] for x in words[a:i + 1])}, words, Path("."), 0)
            if b and abs(b["items"][0]["at"] - words[a]["start"]) < 0.01:
                start = max(0.0, words[a]["start"] - 0.1)
                end = min(length - 0.6, max(start + 2.1, w["end"] + 0.7))
                if start >= first and end - start >= 1.9 and end - start <= 5 and any(fits(n, b, end - start, face_in(track, start, end, 0.85)) for n in CATALOG):
                    lines.append((sum(loud[a:i + 1]) / (i - a + 1), {**b, "from": round(start, 3), "to": round(end, 3), "view": "full"}))
        a = i + 1
    out = sorted(blocks, key=lambda b: b["from"])
    while True:
        edges = [0.0] + [t for b in out for t in (b["from"], b["to"])] + [length]
        best = None
        for g, h in zip(edges[::2], edges[1::2]):
            if h - g < QUIET:
                continue
            for hard, b in lines:
                if b["from"] >= g + 0.4 * (g > 0) and b["to"] <= h - 0.4:
                    value = hard + min(b["from"] - g, h - b["to"]) / 10        # hard, and not against another shot
                    if best is None or value > best[0]:
                        best = (value, b)
        if best is None:
            return out
        out = sorted(out + [best[1]], key=lambda b: b["from"])


def alone(state: dict, seconds: float, face: dict | None, plan: str) -> str:
    """How a stretch of footage without a graphic is shown. Him: mostly plain, a whip now and then. The product: taken as a picture
    of its own (card, lock, strips), turn by turn, plain between two."""
    if state["since"] < 1 or (face and state["since"] < 2):
        return "plain"
    can = [n for n, c in CATALOG.items() if "speaker" in c["kinds"] and n != "crash" and may(n, plan) and seconds >= c["least"] and c.get("needs") != ("noface" if face else "face") and n != state.get("last")]
    if face:
        can = [n for n in can if n in ("whip", "strips", "halo")]
    seen = state.setdefault("seen", [])
    if not can:
        return "plain"
    shot = min(can, key=lambda n: (seen.count(n), (can.index(n) - state["turn"]) % len(can)))
    seen.append(shot)
    return shot


def speaker(a: float, z: float, words: list[dict], loud: list[float], track: list, state: dict, plan: str = "pro") -> list[dict]:
    """The speaker alone from a to z: a new framing about every 3 seconds, cut where a sentence starts or a word is hit hard;
    a crash zoom on the hardest word now and then, a whip after it. One strong cut in three at most."""
    frames, out = ((1.0, .05), (1.16, .04), (1.06, .05), (1.26, .03)), []
    while z - a > 0.02:
        stop, crash = z, False
        if z - a > 3.2:
            spots = [(loud[i] + (0.7 if i and re.search(r"[.!?]$", words[i - 1]["text"]) else 0), w["start"], loud[i]) for i, w in enumerate(words)
                     if a + 1.6 <= w["start"] <= min(a + 3.1, z - 1.3)]
            if spots:
                best = max(spots)
                stop = best[1]
                crash = best[2] > 1.08 and state["since"] >= 2 and best[1] - HIT - a >= 1.1 and z - best[1] >= 1.3 and bool(face_in(track, best[1] - HIT, best[1] + 1.4, 0.85))
                stop -= HIT if crash else 0
        face = face_in(track, a, stop)
        shot = state.pop("next", None) or alone(state, stop - a, face, plan)
        state["since"] = 0 if shot != "plain" else state["since"] + 1
        state["last"] = shot if shot != "plain" else state.get("last")
        zoom, push = frames[state["turn"] % 4] if face else (1.0, .03) if state["turn"] % 2 else (1.09, .03)
        out.append({"from": round(a, 3), "to": round(stop, 3), "shot": shot, "zoom": zoom, "push": push, "face": face})
        if crash:
            state["next"] = "crash"
        a, state["turn"] = stop, state["turn"] + 1
    return out


def in_frames(made: list[dict], frames: list[dict]) -> list[dict]:
    """The scenes over a clip that talkers.py framed: a stretch of footage changes where the frames change, and where two frames stand the
    camera keeps still and the scene says so (the glow round them, the captions between them)."""
    out = []
    for s in made:
        if s["shot"] != "plain":
            g = next((g for g in frames if g["from"] - .01 <= s["from"] < g["to"]), None)
            if s.get("block") or not g:
                out.append(s); continue
            if g["kind"] == "one" and g["to"] - s["from"] >= 1.2:
                out.append({**s, "to": min(s["to"], g["to"])})       # never over a cut of the source
                if s["to"] - g["to"] <= 0.04:
                    continue
                s = {**s, "from": g["to"]}
            s = {**s, "shot": "plain"}
        for g in frames:
            a, z = max(s["from"], g["from"]), min(s["to"], g["to"])
            if z - a > 0.04:
                out.append({**s, "from": round(a, 3), "to": round(z, 3), **({} if g["kind"] == "one" else {"zoom": 1.0, "push": 0.0, "face": None, "two": g["kind"] == "two"})})
    for a, b in zip(out, out[1:]):
        a["to"] = b["from"]
    joined: list[dict] = []
    for s in out:
        if joined and s.get("two") and joined[-1].get("two") and s["shot"] == joined[-1]["shot"] == "plain" and not any(abs(g["from"] - s["from"]) < .05 for g in frames):
            joined[-1]["to"] = s["to"]                   # one still picture is one scene
        else:
            joined.append(s)
    return joined


def scenes(blocks: list[dict], words: list[dict], loud: list[float], length: float, track: list, turn: int, plan: str = "pro") -> list[dict]:
    out, t, used, state = [], 0.0, [], {"since": 0, "turn": turn}
    for b in blocks:
        face = face_in(track, b["from"], b["to"], 0.85)
        name = pick(b, b["to"] - b["from"], face, used, turn + len(used), plan)
        if name is None:
            continue                                     # nothing in the library shows this yet: he stays on screen
        state.pop("next", None)
        out += speaker(t, b["from"], words, loud, track, state, plan)
        out.append({"from": b["from"], "to": b["to"], "shot": name, "face": face, "block": {k: v for k, v in b.items() if k not in ("from", "to", "view", "until")}})
        used.append(name); state["since"] = 0; t = b["to"]
    return out + speaker(t, length, words, loud, track, state, plan)


def schedule(blocks: list[dict], words: list[dict], length: float, first: float) -> list[dict]:
    """Which graphics stand, and from when to when: the most telling first, half a second of footage between two at least. auto_edit's
    own schedule keeps 1.4 s and the hook's 3.2 s free; here a clip without a hook opens on its first graphic."""
    worth, timed = {"list": 5, "versus": 5, "change": 5, "number": 4, "picture": 4, "trend": 3, "phrase": 2}, []
    for b in blocks:
        start = max(0.0, b["items"][0]["at"] - (0.15 if b["type"] != "number" else 0.35))
        end = max(start + A.SHOW[b["type"]], b["items"][-1]["at"] + 1.3)
        ends = [w["end"] for w in words if start + 1.8 <= w["end"] <= end + 0.4]
        end = min(max([e for e in ends if e >= end - 0.9], default=end), length - 0.6, b.get("until") or length)
        if start >= first and 1.6 <= end - start <= 7 and b["items"][-1]["at"] <= end - 0.6:
            timed.append({**b, "from": round(start, 3), "to": round(end, 3)})
    kept: list[dict] = []
    for b in sorted(timed, key=lambda b: (-worth[b["type"]], b["from"])):
        clash = [o for o in kept if not (b["from"] >= o["to"] + 0.5 or b["to"] + 0.5 <= o["from"])]
        if len(clash) == 1 and clash[0]["from"] + 1.6 <= b["from"] - 0.0 and b["from"] > clash[0]["items"][-1]["at"] + 0.6:
            clash[0]["to"] = b["from"]; clash = []       # the one before has been read: straight cut to the next
        if not clash:
            kept.append(b)
    return sorted(kept, key=lambda b: b["from"])


HITS = {"slam": .07, "snap": .07, "spotlight": .1, "outline": 0.0, "bars": .17, "climb": .33}


def sounds(made: list[dict], length: float, out: Path) -> Path:
    """The edit's own sounds, made here from noise and sine (no sample of anyone's), under the voice: a swish where a shot comes in, a low
    hit where something lands, a shutter on a flash."""
    import wave

    import numpy as np
    rate, rng = 48000, np.random.default_rng(7)
    track = np.zeros(int(length * rate) + rate, dtype=np.float32)

    def put(sound, t: float, gain: float) -> None:
        at = max(0, int(t * rate))
        room = track[at:at + len(sound)]
        room += (sound[:len(room)] * gain).astype(np.float32)
    n = int(.34 * rate)
    noise = np.convolve(rng.standard_normal(n + 64), np.hanning(26) / 13, mode="same")[:n]
    swish = noise * np.sin(np.pi * np.linspace(0, 1, n) ** .7) ** 2
    swish = swish - np.convolve(swish, np.ones(240) / 240, mode="same")
    swish /= np.abs(swish).max()
    t = np.arange(int(.42 * rate)) / rate
    hit = np.sin(2 * np.pi * (52 * t + 60 * (1 - np.exp(-t * 26)) / 26)) * np.exp(-t * 11) + .25 * rng.standard_normal(len(t)) * np.exp(-t * 90)
    c = np.arange(int(.09 * rate)) / rate
    click = rng.standard_normal(len(c)) * (np.exp(-c * 160) + .7 * np.exp(-np.abs(c - .045) * 260))
    click = np.diff(click, prepend=0); click /= np.abs(click).max()
    for s in made:
        shot, a, items = s["shot"], s["from"], (s.get("block") or {}).get("items") or []
        if shot == "plain":
            continue
        seconds = s["to"] - a
        if shot == "paparazzi":
            step = min(14, int(seconds * 30 / 5)) / 30
            [put(click, a + .133 + k * step, .16) for k in range(3)]
        elif shot == "flashphoto":
            [put(click, a + k / 30, .16) for k in (2, 13, 24)]
        elif shot == "freeze":
            put(click, a + .1, .18)
        elif shot == "lock":
            put(click, a + .333, .07)
        else:
            put(swish, a - .1, .075)
        if shot == "crash":
            put(hit, a + HIT, .2)
        elif shot in ("versusslam", "shove") and len(items) > 1:
            put(hit, max(a + .5, items[1]["at"] + .1), .24)
        elif shot == "tiles":
            [put(hit, i["at"], .13) for i in items]
        elif shot in HITS and items:
            put(hit, max(a + .3, items[(s["block"].get("key") or 0) if shot == "outline" else 0]["at"] + HITS[shot]), .24 if shot == "slam" else .15)
    with wave.open(str(out), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate)
        f.writeframes((np.clip(track, -1, 1) * 32767).astype("<i2").tobytes())
    return out


def plan(clip: Path, sheet: dict, proposals: list[dict], folder: Path, look: int = 0, tier: str = "pro", brand: dict | None = None, pictures: list[dict] | None = None) -> dict:
    words, length = [w for w in sheet["words"] if w["end"] > w["start"]], float(sheet["duration"])
    wide = A.is_wide(clip)
    track, loud, frames = [] if wide else faces(clip), A.loud_words(clip, words), sheet.get("frames")
    if frames:                                           # where two frames stand no shot may crop to a face
        track = [(t, f if any(g["kind"] == "one" and g["from"] <= t < g["to"] for g in frames) else None) for t, f in track]
    single, seen, refused = own_pictures(words, pictures or [], folder) if tier in PRO else [], set(), []
    for k, p in enumerate((proposals + A.own_numbers(words))[:36]):
        b = A.block_from(p, words, folder, k)
        if not b:
            refused.append([p.get("type"), str(p.get("quote"))[:60]]); continue
        if b["type"] == "number":
            b = whole_range(b, words)
        if b["type"] == "phrase" and not (b := whole_line(b, words)):
            refused.append(["phrase", "too long to its end"]); continue
        mark = (b["type"], b.get("value"), b["items"][0]["text"], b["items"][0]["at"] if b["type"] != "picture" else 0)
        if mark not in seen and any(set(kinds_of(b)) & set(s["kinds"]) for s in CATALOG.values()):
            seen.add(mark); single.append(b)
    blocks, style = own_lines(schedule(single, words, length, A.HOOK_FREE if sheet.get("hook_text") else 0.0), words, loud, length, track, A.HOOK_FREE if sheet.get("hook_text") else 0.0), sheet.get("style") or {}
    made = scenes(blocks, words, loud, length, track, look, tier)
    if frames:
        made = in_frames(made, frames)
    if tier in PRO:
        for s in made:
            s["path"] = path_in(track, s["from"], s["to"], s.get("face")) or []
    if not os.getenv("GOCLIP_TASK_TOKEN"):
        print(json.dumps({"library_edit": {"valid": len(single), "shown": [[s["shot"], s["from"], s["to"]] for s in made], "refused": refused, "face_seen": round(sum(bool(f) for _, f in track) / max(1, len(track)), 2), "wide": wide}}, ensure_ascii=False), flush=True)
    return on_stage({"duration": length, "camera": sheet.get("camera"), "look": A.LOOKS[look % 3], "accent": style.get("caption_color") or "#ffd60a", "captionLook": style.get("caption_look") or "", "hook": sheet.get("hook_text") or "",
            "frames": frames or [], "face": None, "hookFace": A.face_at_start(clip), "wide": wide, "brand": brand if tier in PRO else None, "tier": tier, "scenes": made, "captions": captions_pro(words, length, loud) if tier in PRO else A.captions(words, length)})


def on_stage(the_plan: dict) -> dict:
    """The shared screen on every plan (owner 2026-12-30): a graphic that would cover the one who talks goes under him. Where nobody is filmed it fills the frame."""
    shots, made, was = (the_plan.get("camera") or {}).get("shots") or [], [], False
    for s in the_plan["scenes"]:
        s = {k: v for k, v in s.items() if k not in ("stage", "grow")}
        seen = sum(max(0.0, min(s["to"], c["to"]) - max(s["from"], c["from"])) for c in shots if c.get("path"))
        now = s["shot"] in HIDES and seen >= 0.7 * (s["to"] - s["from"])
        if now:
            s = {**s, "stage": True, **({"grow": True} if made and not was and not s.get("two") else {})}
            s.pop("two", None)
        made.append(s); was = now
    return {**the_plan, "scenes": made}


def picture_file(source: Path, folder: Path, key: str) -> dict:
    """A customer's own picture, opened and written again small and clean (never the uploaded bytes in the render)."""
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 60_000_000
    with Image.open(source, formats=("PNG", "JPEG")) as raw:
        im = ImageOps.exif_transpose(raw).convert("RGBA")
    im.thumbnail((1600, 1600)); im.save(folder / f"own-{key}.png")
    return {"src": f"own-{key}.png", "ratio": round(im.width / im.height, 3), "own": True}


def own_pictures(words: list[dict], pictures: list[dict], folder: Path) -> list[dict]:
    """His own screenshots and photos (Pro), each shown the first time its name is said. pictures: [{id, name, file}]."""
    out = []
    for p in pictures:
        hit = A.find(words, p["name"])
        if hit:
            out.append({"type": "picture", "items": [{"text": p["name"], "at": round(words[hit[0]]["start"], 3)}], **picture_file(p["file"], folder, p["id"])})
    return out


KINDS = {"number": "Number", "picture": "Picture", "phrase": "Words", "list": "List", "versus": "Comparison", "trend": "Up or down"}


def shots_of(the_plan: dict) -> list[dict]:
    """The graphics a customer can swap or take out: when each stands and what it is."""
    out = []
    for s in the_plan["scenes"]:
        b = s.get("block")
        if b:
            said = (" " if b["type"] == "phrase" else " / ").join(str(i.get("text", "")) for i in b.get("items") or [] if i.get("text"))
            out.append({"at": round(s["from"], 1), "what": f"{KINDS.get(b['type'], 'Graphic')}: {said}"[:110]})
        elif s["shot"] != "plain":
            out.append({"at": round(s["from"], 1), "what": "Frame effect"})
    return out


def change(the_plan: dict, order: str, name: str = "", shown: dict | None = None) -> dict:
    """One change on a finished edit's own plan (Pro): "remove:<seconds>", "swap:<seconds>", "picture:<seconds>:<id>" or "look:<name>". Everything else stays as it was."""
    what, _, value = order.partition(":")
    value, _, picture = value.partition(":")
    if what == "second":
        return second(the_plan)
    if what == "look" and value in A.LOOKS:
        return {**the_plan, "look": value}
    if what not in ("remove", "swap", "picture"):
        raise ValueError(f"unknown change: {order}")
    made = [dict(s) for s in the_plan["scenes"]]
    can = [k for k, s in enumerate(made) if s["shot"] != "plain"]
    k = min(can, key=lambda k: abs(made[k]["from"] - float(value)), default=None)
    if k is None or abs(made[k]["from"] - float(value)) > 0.3:
        raise ValueError("that graphic is not in this edit any more")
    s = made[k]
    if what == "remove":
        s.pop("block", None); s.update(shot="plain", zoom=1.0, push=0.05)
        made = in_frames(made, the_plan.get("frames") or []) if the_plan.get("frames") else made
        return {**the_plan, "scenes": made}
    if what == "picture":                                # one of his own pictures in this graphic's place
        s["block"] = {"type": "picture", "items": [{"text": name, "at": s["from"]}], "src": f"own-{picture}.png", "own": True, **(shown or {})}; s.pop("tried", None)
    seconds, tier, tried = s["to"] - s["from"], the_plan.get("tier") or "pro", [*(s.get("tried") or []), s["shot"]]
    if s.get("block"):
        fit = [n for n in CATALOG if may(n, tier) and n != s["shot"] and fits(n, s["block"], seconds, s.get("face"))]
    else:
        fit = [n for n, c in CATALOG.items() if may(n, tier) and n != s["shot"] and "speaker" in c["kinds"] and seconds + .02 >= c["least"] and (c.get("needs") != "noface" or not s.get("face"))
               and (c.get("needs") != "face" or s.get("face"))]
    if not fit:
        raise ValueError("no other shot can show this one; take it out instead")
    others = [m["shot"] for m in made]
    fresh = [n for n in fit if n not in tried and n not in others] or [n for n in fit if n not in tried]
    s["shot"] = fresh[0] if fresh else min(fit, key=lambda n: max(i for i, x in enumerate(tried) if x == n))      # all seen: the one seen longest ago
    s["tried"] = tried[-8:]
    return {**the_plan, "scenes": made}


def second(the_plan: dict) -> dict:
    """Another version of a finished edit (Pro): the same words at the same moments, every graphic by another shot, in the next look."""
    now = {**the_plan, "look": A.LOOKS[(A.LOOKS.index(the_plan["look"]) + 1) % len(A.LOOKS)]}
    for s in the_plan["scenes"]:
        if s["shot"] != "plain":
            try:
                now = change(now, f"swap:{s['from']}")
            except ValueError:
                pass                                     # only one shot can show this: it stays
    return now


def keep(the_plan: dict, folder: Path, out: Path) -> Path:
    """What a later change needs: the plan and the pictures in it (never the clip, it is in storage already)."""
    import tarfile
    (folder.parent / "plan.json").write_text(json.dumps(the_plan, ensure_ascii=False), encoding="utf-8")
    with tarfile.open(out, "w:gz") as pack:
        pack.add(folder.parent / "plan.json", "plan.json")
        for f in sorted(folder.iterdir()):
            if f.is_file() and f.name not in ("clip.mp4", "wide.mp4", "Cap.ttf", "Serif.woff2"):
                pack.add(f, "public/" + f.name)
    return out


def remake(clip: Path, project: Path, order: str, work: Path, out: Path, picture: dict | None = None, style: dict | None = None, tag=None) -> dict:
    """The finished edit with one change, from its kept plan: nothing is read again and no model is asked."""
    import tarfile

    from .pro_edit import probe, problems, read_frames
    shutil.rmtree(work, ignore_errors=True); (work / "public").mkdir(parents=True)
    with tarfile.open(project) as pack:
        pack.extractall(work, filter="data")
    shown = None
    if picture:
        shown = picture_file(picture["file"], work / "public", picture["id"])
    the_plan = change(json.loads((work / "plan.json").read_text(encoding="utf-8")), order, (picture or {}).get("name", ""), shown)
    if not clip.with_name("wide.mp4").exists():
        the_plan = {**the_plan, "camera": None}
    the_plan = on_stage(the_plan)
    took = {**render(clip, the_plan, work / "public", work / "base.mp4"), "shots": shots_of(the_plan)}
    with_captions(tag(work / "base.mp4") if tag else work / "base.mp4", the_plan, style or caption_style(the_plan), work, out)
    info = probe(out)
    found = problems(info, probe(clip), read_frames(out, info["duration"], work / "sheet.jpg", 1.0))
    if found:
        raise RuntimeError("the changed edit is not good enough to keep: " + "; ".join(found))
    keep(the_plan, work / "public", work / "project.tgz")
    return took


def render(clip: Path, the_plan: dict, folder: Path, out: Path) -> dict:
    """Remotion draws the picture; the clip's own sound goes back under it, a soft swish added where a shot comes in."""
    from .pro_edit import probe
    shutil.copy(ROOT / "assets/fonts/captions/Poppins-ExtraBold.ttf", folder / "Cap.ttf")
    shutil.copy(ROOT / "assets/fonts/captions/InstrumentSerif-Italic.woff2", folder / "Serif.woff2")
    shutil.copy(clip, folder / "clip.mp4")
    if any(s.get("stage") for s in the_plan["scenes"]):
        shutil.copy(clip.with_name("wide.mp4"), folder / "wide.mp4")
    props, silent, browser, began = folder.parent / "plan.json", folder.parent / "silent.mp4", os.getenv("REMOTION_BROWSER"), time.time()
    props.write_text(json.dumps(the_plan, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["npx", "remotion", "render", "library/index.ts", "library", str(silent.resolve()), f"--props={props.resolve()}", f"--public-dir={folder.resolve()}", "--muted", "--codec=h264", "--crf=19",
                    "--x264-preset=veryfast", "--jpeg-quality=88", "--bundle-cache=false", "--log=error", f"--concurrency={os.cpu_count() or 2}", *([f"--browser-executable={browser}"] if browser else [])], cwd=ROOT / "remotion", check=True)
    swish = sounds(the_plan["scenes"], the_plan["duration"], folder.parent / "sounds.wav")
    mixed = ["-filter_complex", "[1:a][2:a]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"] if probe(clip)["sound"] else ["-map", "0:v", "-map", "2:a", "-c:v", "copy", "-c:a", "aac"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(clip), "-i", str(swish), *mixed, "-movflags", "+faststart", "-map_metadata", "-1", str(out)], check=True)
    return {"render_s": round(time.time() - began, 1)}


def with_captions(bare: Path, the_plan: dict, style: dict, work: Path, out: Path) -> dict:
    """The edit without captions is kept (base.mp4) with its caption layer beside it (caps.json); the finished one has them laid over."""
    from . import caption_layer as C
    base, told = work / "base.mp4", C.of_plan(the_plan)
    if bare != base:
        shutil.copy(bare, base)
    (work / "caps.json").write_text(json.dumps({**told, "style": style}, ensure_ascii=False), encoding="utf-8")
    C.bake(base, told, style, work / "caps", out)
    return style


def caption_style(the_plan: dict) -> dict:
    """A customer's own choice, else his brand kit, else the plan's usual: Pro the serif, the others the block."""
    from .caption_layer import style_of
    kept = the_plan.get("captionStyle") or {}
    colour = kept.get("colour") or (the_plan.get("brand") or {}).get("colour") or the_plan.get("accent") or ""
    return style_of(kept.get("look") or ("serif" if the_plan.get("tier") in PRO else "block"), colour, kept.get("variant") or the_plan.get("captionLook") or "")


def edit(clip: Path, sheet: dict, ask, work: Path, out: Path, look: int = 0, tier: str = "pro", brand: dict | None = None, pictures: list[dict] | None = None, tag=None) -> dict:
    """The whole library edit of one clip. ask(text) -> the reading's proposals."""
    from concurrent.futures import ThreadPoolExecutor

    from .pro_edit import probe, problems, read_frames
    folder = work / "public"
    shutil.rmtree(work, ignore_errors=True); folder.mkdir(parents=True)
    if brand and brand.get("file"):
        shutil.copy(brand["file"], folder / "logo.png"); brand = {"colour": brand.get("colour"), "logo": "logo.png"}
    said = A.lines_for_model(sheet["words"])
    with ThreadPoolExecutor(2) as both:
        first, second = both.map(ask, (said, said))
    if sheet.get("camera") and not clip.with_name("wide.mp4").exists():
        sheet = {**sheet, "camera": None}
    the_plan = plan(clip, sheet, first + second, folder, look, tier, brand, pictures)
    took = {**render(clip, the_plan, folder, work / "base.mp4"), "shots": [s["shot"] for s in the_plan["scenes"]], "graphics": shots_of(the_plan)}
    with_captions(tag(work / "base.mp4") if tag else work / "base.mp4", the_plan, caption_style(the_plan), work, out)
    info = probe(out)
    found = problems(info, probe(clip), read_frames(out, info["duration"], work / "sheet.jpg", 1.0))
    if found:
        raise RuntimeError("the library edit is not good enough to keep: " + "; ".join(found))
    keep(the_plan, folder, work / "project.tgz")
    return took


def trial(job: str, numbers: list[int], work: Path) -> None:
    """Library edits of clips already in storage, kept beside them as -library.mp4; nothing is replaced or posted. The stills go to <work>/stills."""
    from .pro_edit import _put, _store, brand_kit
    tier = os.getenv("TIER") or "pro"
    store, stills = _store(), work / "stills"
    stills.mkdir(parents=True, exist_ok=True)
    for k, n in enumerate(numbers):
        base, src = f"temp/goclip/{job}/goclip-{n:02d}", work / f"in{n}"
        src.mkdir(parents=True, exist_ok=True)
        for key, name in ((base + "-src.mp4", "clip.mp4"), (base + "-edit.json", "clip.json")):
            subprocess.run(["curl", "-sSfL", "-o", str(src / name), store._presign("GET", key, 900)], check=True)
        sheet, (kit, logo) = json.loads((src / "clip.json").read_text(encoding="utf-8")), brand_kit(src, job)
        sheet["style"] = {"caption_color": kit.get("caption_color") or "", "caption_look": kit.get("caption_look") or ""}
        ask = A.kept_readings(job, n)
        if ask is None and not os.getenv("NEW_READING"):
            raise RuntimeError(f"clip {n} has no kept reading; NEW_READING=1 pays for one")
        took = edit(src / "clip.mp4", sheet, ask or A.asker(job), work / f"w{n}", src / "library.mp4", k, tier, {"colour": kit.get("color"), "file": logo})
        _put(store, src / "library.mp4", base + f"-library-{tier}.mp4", "video/mp4")
        shutil.copy(work / f"w{n}" / "sheet.jpg", stills / f"{job}-{n}-{tier}.jpg")
        print(json.dumps({"goclip_library": f"{job}/{n}", "plan": tier, "seconds": sheet["duration"], "cpus": os.cpu_count(), **took}), flush=True)


if __name__ == "__main__":
    trial(sys.argv[1], [int(n) for n in sys.argv[2].split(",")], Path(sys.argv[3]))
