"""Whole sentences of a film's kept voice, in order, with our mix (.github/workflows/reel-sound.yml). Out: out/sound.m4a, out/times.json (words and parts)."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

GAP = 0.16


def plain(w: str) -> str:
    return re.sub(r"[^a-z0-9.]", "", w.lower()).strip(".")


def find(words: list[dict], part: str) -> tuple[int, int]:
    """The first and last word of a sentence, by its first and last words."""
    first, last = ([plain(x) for x in side.split()] for side in part.split("..."))
    said = [plain(w["w"]) for w in words]
    a = next(i for i in range(len(said)) if said[i:i + len(first)] == first)
    b = next(i for i in range(a, len(said)) if said[i:i + len(last)] == last)
    return a, b + len(last) - 1


def cut(words: list[dict], parts: list[str], end: float) -> tuple[list[tuple[float, float]], list[dict], list[float]]:
    spans, out, starts, at = [], [], [], 0.0
    for p in parts:
        a, b = find(words, p)
        x = max(0.0, words[a]["start"] - .05, (words[a - 1]["end"] + words[a]["start"]) / 2 if a else 0.0)
        y = min(words[b]["end"] + GAP, (words[b]["end"] + words[b + 1]["start"]) / 2 if b + 1 < len(words) else end)
        starts.append(round(at, 3))
        out += [{"w": w["w"], "start": round(at + w["start"] - x, 3), "end": round(at + w["end"] - x, 3)} for w in words[a:b + 1]]
        spans.append((x, y))
        at += y - x
    return spans, out, [*starts, round(at, 3)]


def main() -> None:
    from golide_engine.edit import mix
    from golide_engine.edit.scene_writer import get
    film, parts = os.environ["FILM"], [p.strip() for p in os.environ["PARTS"].split("|") if p.strip()]
    script = get(f"client-{film}", "script.txt").decode()
    voice = timed = None
    for s in (script, script.strip(), script.strip() + "\n"):      # the key is the script's own fingerprint
        key = f"client-{film}-{hashlib.sha256(s.encode()).hexdigest()[:12]}"
        voice, timed = get(key, "voice.mp3"), get(key, "words.json")
        if voice and timed:
            break
    if not (voice and timed):
        raise SystemExit("::error::the kept voice was not found; nothing is read again")
    Path("out").mkdir(exist_ok=True)
    Path("voice.mp3").write_bytes(voice)
    words = [{"w": str(w.get("word", w.get("text", ""))).strip(), "start": float(w["start"]), "end": float(w["end"])} for w in json.loads(timed)]
    spans, said, starts = cut(words, parts, words[-1]["end"] + .6)
    f = "".join(f"[0:a]atrim={x:.3f}:{y:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st={y - x - .04:.3f}:d=0.04[a{i}];" for i, (x, y) in enumerate(spans))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "voice.mp3", "-filter_complex", f + "".join(f"[a{i}]" for i in range(len(spans))) + f"concat=n={len(spans)}:v=0:a=1,apad=pad_dur=1.2[o]",
                    "-map", "[o]", "-ar", "44100", "cut.wav"], check=True)
    seconds = starts[-1] + 1.0
    sound = mix.build({"duration": seconds, "mood": "upbeat", "scenes": []}, Path("cut.wav"), [{"kind": "whoosh", "t": t} for t in starts[1:-1]], Path("mix.wav"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(sound), "-t", f"{seconds:.3f}", "-c:a", "aac", "-b:a", "256k", "out/sound.m4a"], check=True)
    Path("out/times.json").write_text(json.dumps({"seconds": seconds, "parts": starts, "words": said}), encoding="utf-8")
    print(json.dumps({"seconds": seconds, "parts": starts, "said": " ".join(w["w"] for w in said)}))


if __name__ == "__main__":
    main()
