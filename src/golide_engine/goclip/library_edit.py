"""GoClip's library edit (owner 2026-12-26: "beat Opus Clip in edit"). TRIAL: customers get `auto_edit.py` until he approves the trial clips.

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
QUIET = 7.0                          # seconds without a shot of the library before one of his own lines gets one
HIT = 0.6                            # crash: seconds from the start of the scene to the hit (18 frames)


def kinds_of(b: dict) -> list[str]:
    """What a block is in the catalogue's words."""
    if b["type"] == "number":
        percent = str(b.get("suffix") or "").startswith("%") and 0 < b["value"] <= 100
        return ["percent", "number"] if percent else ["number"]
    if b["type"] == "picture":
        return ["logo"] if b.get("mark") else ["photo"]
    return [b["type"]]


def fits(name: str, b: dict, seconds: float, face: dict | None) -> bool:
    shot = CATALOG[name]
    if not set(shot["kinds"]) & set(kinds_of(b)) or seconds + 0.02 < shot["least"]:
        return False
    if shot.get("needs") == "face" and not face:
        return False
    if "face" in shot and not (shot["face"][0] <= face["y"] <= shot["face"][1] and face["h"] <= shot["face"][2]):
        return False
    if b["type"] == "phrase" and len(b["items"]) > shot.get("words", 99):
        return False
    return b["type"] != "number" or b["value"] >= shot.get("over", 0)


def pick(b: dict, seconds: float, face: dict | None, used: list[str], turn: int) -> str | None:
    """The shot for a block: one this clip has not shown, else the one shown longest ago; never the last one again."""
    can = [n for n in CATALOG if fits(n, b, seconds, face)]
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


def own_lines(blocks: list[dict], words: list[dict], loud: list[float], length: float, track: list) -> list[dict]:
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
                if start >= A.HOOK_FREE and end - start >= 2 and end - start <= 5 and any(fits(n, b, end - start, face_in(track, start, end, 0.85)) for n in CATALOG):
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
                if b["from"] >= g + A.GAP and b["to"] <= h - A.GAP:
                    value = hard + min(b["from"] - g, h - b["to"]) / 10        # hard, and not against another shot
                    if best is None or value > best[0]:
                        best = (value, b)
        if best is None:
            return out
        out = sorted(out + [best[1]], key=lambda b: b["from"])


def speaker(a: float, z: float, words: list[dict], loud: list[float], track: list, state: dict) -> list[dict]:
    """The speaker alone from a to z: a new framing about every 3 seconds, cut where a sentence starts or a word is hit hard;
    a crash zoom on the hardest word now and then, a whip after it. One strong cut in three at most."""
    frames, out = ((1.0, .05), (1.16, .04), (1.06, .05), (1.26, .03)), []
    while z - a > 0.02:
        stop, crash = z, False
        if z - a > 3.4:
            spots = [(loud[i] + (0.7 if i and re.search(r"[.!?]$", words[i - 1]["text"]) else 0), w["start"], loud[i]) for i, w in enumerate(words)
                     if a + 1.7 <= w["start"] <= min(a + 3.9, z - 1.3)]
            if spots:
                best = max(spots)
                stop = best[1]
                crash = best[2] > 1.2 and state["since"] >= 2 and best[1] - HIT - a >= 1.1 and z - best[1] >= 1.3 and bool(face_in(track, best[1] - HIT, best[1] + 1.4, 0.85))
                stop -= HIT if crash else 0
        face = face_in(track, a, stop)
        shot = state.pop("next", None) or ("whip" if state["since"] >= 3 and z - a >= 1.2 and out else "plain")
        state["since"] = 0 if shot != "plain" else state["since"] + 1
        zoom, push = frames[state["turn"] % 4] if face else (1.0, .03) if state["turn"] % 2 else (1.09, .03)
        out.append({"from": round(a, 3), "to": round(stop, 3), "shot": shot, "zoom": zoom, "push": push, "face": face})
        if crash:
            state["next"] = "crash"
        a, state["turn"] = stop, state["turn"] + 1
    return out


def scenes(blocks: list[dict], words: list[dict], loud: list[float], length: float, track: list, turn: int) -> list[dict]:
    out, t, used, state = [], 0.0, [], {"since": 0, "turn": turn}
    for b in blocks:
        face = face_in(track, b["from"], b["to"], 0.85)
        name = pick(b, b["to"] - b["from"], face, used, turn + len(used))
        if name is None:
            continue                                     # nothing in the library shows this yet: he stays on screen
        state.pop("next", None)
        out += speaker(t, b["from"], words, loud, track, state)
        out.append({"from": b["from"], "to": b["to"], "shot": name, "face": face, "block": {k: v for k, v in b.items() if k not in ("from", "to", "view", "until")}})
        used.append(name); state["since"] = 0; t = b["to"]
    return out + speaker(t, length, words, loud, track, state)


def plan(clip: Path, sheet: dict, proposals: list[dict], folder: Path, look: int = 0) -> dict:
    words, length = [w for w in sheet["words"] if w["end"] > w["start"]], float(sheet["duration"])
    wide = A.is_wide(clip)
    track, loud = [] if wide else faces(clip), A.loud_words(clip, words)
    single, seen, refused = [], set(), []
    for k, p in enumerate((proposals + A.own_numbers(words))[:36]):
        b = A.block_from(p, words, folder, k)
        if not b:
            refused.append([p.get("type"), str(p.get("quote"))[:60]]); continue
        mark = (b["type"], b.get("value"), b["items"][0]["text"], b["items"][0]["at"] if b["type"] != "picture" else 0)
        if mark not in seen and any(set(kinds_of(b)) & set(s["kinds"]) for s in CATALOG.values()):
            seen.add(mark); single.append(b)
    blocks, style = own_lines([b for b in A.schedule(single, words, length, bool(wide))], words, loud, length, track), sheet.get("style") or {}
    made = scenes(blocks, words, loud, length, track, look)
    if not os.getenv("GOCLIP_TASK_TOKEN"):
        print(json.dumps({"library_edit": {"valid": len(single), "shown": [[s["shot"], s["from"], s["to"]] for s in made], "refused": refused, "face_seen": round(sum(bool(f) for _, f in track) / max(1, len(track)), 2), "wide": wide}}, ensure_ascii=False), flush=True)
    return {"duration": length, "look": A.LOOKS[look % 3], "accent": style.get("caption_color") or "#ffd60a", "captionLook": style.get("caption_look") or "", "hook": sheet.get("hook_text") or "",
            "face": None, "hookFace": A.face_at_start(clip), "wide": wide, "scenes": made, "captions": A.captions(words, length)}


def render(clip: Path, the_plan: dict, folder: Path, out: Path) -> dict:
    """Remotion draws the picture; the clip's own sound goes back under it, a soft swish added where a shot comes in."""
    from .pro_edit import probe
    shutil.copy(ROOT / "assets/fonts/captions/Poppins-ExtraBold.ttf", folder / "Cap.ttf")
    shutil.copy(clip, folder / "clip.mp4")
    props, silent, browser, began = folder.parent / "plan.json", folder.parent / "silent.mp4", os.getenv("REMOTION_BROWSER"), time.time()
    props.write_text(json.dumps(the_plan, ensure_ascii=False), encoding="utf-8")
    subprocess.run(["npx", "remotion", "render", "library/index.ts", "library", str(silent.resolve()), f"--props={props.resolve()}", f"--public-dir={folder.resolve()}", "--muted", "--codec=h264", "--crf=19",
                    "--x264-preset=veryfast", "--jpeg-quality=88", "--bundle-cache=false", "--log=error", f"--concurrency={os.cpu_count() or 2}", *([f"--browser-executable={browser}"] if browser else [])], cwd=ROOT / "remotion", check=True)
    swish = A.swishes([s["from"] for s in the_plan["scenes"] if s["shot"] != "plain"], the_plan["duration"], folder.parent / "swish.wav")
    mixed = ["-filter_complex", "[1:a][2:a]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"] if probe(clip)["sound"] else ["-map", "0:v", "-map", "2:a", "-c:v", "copy", "-c:a", "aac"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(clip), "-i", str(swish), *mixed, "-movflags", "+faststart", "-map_metadata", "-1", str(out)], check=True)
    return {"render_s": round(time.time() - began, 1)}


def edit(clip: Path, sheet: dict, ask, work: Path, out: Path, look: int = 0) -> dict:
    """The whole library edit of one clip. ask(text) -> the reading's proposals."""
    from concurrent.futures import ThreadPoolExecutor

    from .pro_edit import probe, problems, read_frames
    folder = work / "public"
    shutil.rmtree(work, ignore_errors=True); folder.mkdir(parents=True)
    said = A.lines_for_model(sheet["words"])
    with ThreadPoolExecutor(2) as both:
        first, second = both.map(ask, (said, said))
    the_plan = plan(clip, sheet, first + second, folder, look)
    took = {**render(clip, the_plan, folder, out), "shots": [s["shot"] for s in the_plan["scenes"]]}
    info = probe(out)
    found = problems(info, probe(clip), read_frames(out, info["duration"], work / "sheet.jpg", 1.0))
    if found:
        raise RuntimeError("the library edit is not good enough to keep: " + "; ".join(found))
    return took


def trial(job: str, numbers: list[int], work: Path) -> None:
    """Library edits of clips already in storage, kept beside them as -library.mp4; nothing is replaced or posted. The stills go to <work>/stills."""
    from .pro_edit import _put, _store, brand_kit
    store, stills = _store(), work / "stills"
    stills.mkdir(parents=True, exist_ok=True)
    for k, n in enumerate(numbers):
        base, src = f"temp/goclip/{job}/goclip-{n:02d}", work / f"in{n}"
        src.mkdir(parents=True, exist_ok=True)
        for key, name in ((base + "-src.mp4", "clip.mp4"), (base + "-edit.json", "clip.json")):
            subprocess.run(["curl", "-sSfL", "-o", str(src / name), store._presign("GET", key, 900)], check=True)
        sheet, (kit, _) = json.loads((src / "clip.json").read_text(encoding="utf-8")), brand_kit(src, job)
        sheet["style"] = {"caption_color": kit.get("caption_color") or "", "caption_look": kit.get("caption_look") or ""}
        ask = A.kept_readings(job, n)
        if ask is None and not os.getenv("NEW_READING"):
            raise RuntimeError(f"clip {n} has no kept reading; NEW_READING=1 pays for one")
        took = edit(src / "clip.mp4", sheet, ask or A.asker(job), work / f"w{n}", src / "library.mp4", k)
        _put(store, src / "library.mp4", base + "-library.mp4", "video/mp4")
        shutil.copy(work / f"w{n}" / "sheet.jpg", stills / f"{job}-{n}.jpg")
        print(json.dumps({"goclip_library": f"{job}/{n}", "seconds": sheet["duration"], "cpus": os.cpu_count(), **took}), flush=True)


if __name__ == "__main__":
    trial(sys.argv[1], [int(n) for n in sys.argv[2].split(",")], Path(sys.argv[3]))
