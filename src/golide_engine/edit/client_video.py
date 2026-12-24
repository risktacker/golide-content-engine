"""A client's full video (owner 2026-12-24): 1 to 5 minutes, our AI voice, the client's own brand; never Goli, never posted.

The words come from a writer that read the client's site (config/client-script-brief.md, .github/workflows/client-video.yml).
Here: one read of them, whole sentences as scenes, the same scene writers as our own videos (scene_writer.py, on the owner's
Claude plan only), joined with music, sounds and a captions file.

    make --name posy-full --spec spec.json --script script.txt --folder work
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

FPS, SIZE, BOX = 30, [1920, 1080], [96, 60, 1824, 1020]
SHORTEST, LONGEST, HOLD = 4.0, 13.0, 1.4      # a scene's seconds; how long the last picture stays after the last word
WORDS_A_MINUTE = 150
STOP = re.compile(r"[.!?][\"')\]]*$")


def script_problems(text: str, minutes: int) -> list[str]:
    n, want = len(text.split()), minutes * WORDS_A_MINUTE
    wrong = [] if .9 * want <= n <= 1.06 * want else [f"{n} words; {minutes} min needs {round(.9 * want)} to {round(1.06 * want)}"]
    if re.search(r"[\[\]{}#*_<>]|\.\.\.|https?://", text):
        wrong.append("the script holds a mark, a tag, '...' or a link: only spoken words")
    return wrong


def beats(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Whole sentences, joined until a scene has time to breathe; every scene starts where the one before ends."""
    said = [{"w": str(w.get("word", w.get("text", ""))).strip(), "start": float(w["start"]), "end": float(w["end"])} for w in words]
    said = [w for w in said if w["w"]]
    if not said:
        raise ValueError("the voice has no word timings")
    groups: list[list[dict[str, Any]]] = [[]]
    for i, w in enumerate(said):
        groups[-1].append(w)
        if i + 1 == len(said):
            break
        long = said[i + 1]["start"] - groups[-1][0]["start"]
        ends = bool(STOP.search(w["w"]))
        if (ends and long >= SHORTEST) or (long >= LONGEST and w["w"].endswith((",", ";", ":"))):
            groups.append([])
    if len(groups) > 1 and groups[-1][-1]["end"] - groups[-1][0]["start"] < 2.0:      # no sliver at the end
        last = groups.pop()
        groups[-1] += last
    at = [0.0] + [g[0]["start"] for g in groups[1:]] + [said[-1]["end"] + HOLD]
    out = []
    for k, g in enumerate(groups):
        a, b = at[k], at[k + 1]
        out.append({"id": f"b{int(round(a * 100)):06d}", "start": round(a, 3), "seconds": round(b - a, 3),
                    "frames": round(b * FPS) - round(a * FPS), "said": " ".join(w["w"] for w in g),
                    "words": [{"w": w["w"], "at": round(w["start"] - a, 2)} for w in g], "storyboard": []})
    out[0]["role"], out[-1]["role"] = "opening", "ending"
    return out


def captions(words: list[dict[str, Any]], most: int = 42) -> str:
    """The .srt the client uploads beside the video."""
    stamp = lambda t: f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d},{int(round(t % 1 * 1000)) % 1000:03d}"
    rows, row = [], []
    for w in words:
        text = str(w.get("word", w.get("text", ""))).strip()
        if row and len(" ".join(x[0] for x in row)) + len(text) >= most:
            rows.append(row)
            row = []
        row.append((text, float(w["start"]), float(w["end"])))
        if STOP.search(text):
            rows.append(row)
            row = []
    rows += [row] if row else []
    return "\n".join(f"{i}\n{stamp(r[0][1])} --> {stamp(r[-1][2])}\n{' '.join(x[0] for x in r)}\n" for i, r in enumerate(rows, 1))


def read(script: str, name: str, folder: Path) -> tuple[Path, list[dict[str, Any]]]:
    """One read, paid once: the same words are never read twice."""
    from .scene_writer import get, put
    key = f"client-{name}-{hashlib.sha256(script.encode()).hexdigest()[:12]}"
    mp3, timed = folder / "voice.mp3", folder / "words.json"
    kept, times = get(key, "voice.mp3"), get(key, "words.json")
    if kept and times:
        mp3.write_bytes(kept)
        timed.write_bytes(times)
        print(json.dumps({"status": "voice_kept"}))
        return mp3, json.loads(times)
    from ..providers.elevenlabs import ElevenLabsVoiceProvider
    cfg = json.loads(Path("config/providers.json").read_text(encoding="utf-8"))["voice"]
    voice = ElevenLabsVoiceProvider(model=cfg["model"], voice_id=cfg["voice_id"], voice_settings=cfg.get("voice_settings"),
                                    max_characters_per_request=cfg.get("max_characters_per_request", 9800),
                                    monthly_character_limit=cfg.get("monthly_character_limit", 115000), hook_takes=1)
    done = voice.synthesize(script, mp3).details
    timed.write_text(json.dumps(done["words"]), encoding="utf-8")
    put(key, "voice.mp3", mp3.read_bytes(), "audio/mpeg")
    put(key, "words.json", timed.read_bytes(), "application/json")
    print(json.dumps({"status": "voice_read", "characters": done["characters"]}))
    return mp3, done["words"]


def make(name: str, spec: dict[str, Any], script: str, folder: Path) -> Path:
    from . import mix, scene_writer
    folder.mkdir(parents=True, exist_ok=True)
    mp3, words = read(script, name, folder)
    todo = beats(words)
    payload = {"brief": "client-video-brief", "plan_only": True, "title": spec["product"], "format": "long", "size": SIZE, "content_box": BOX,
               "fps": FPS, "product": spec["product"], "site": spec["site"], "brand": spec.get("brand") or {}, "facts": spec["facts"],
               **({"change": spec["change"]} if spec.get("change") else {}), "beats": todo}
    clips = scene_writer.write(name, payload, mp3, folder / "scenes")
    short = [b["id"] for b in todo if scene_writer.frames_of(clips[b["id"]]) < b["frames"] - 1]
    if short:
        raise RuntimeError(f"scenes too short: {short[:8]}")
    parts = []
    for b in todo:                             # every scene at exactly its own length, so the pictures stay on the words
        part = folder / f"{b['id']}.ts"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clips[b["id"]]), "-an", "-vf", f"tpad=stop_mode=clone:stop=2,fps={FPS},format=yuv420p",
                        "-frames:v", str(b["frames"]), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-f", "mpegts", str(part)], check=True)
        parts.append(f"file '{part.resolve()}'")
    (folder / "parts.txt").write_text("\n".join(parts), encoding="utf-8")
    seconds = sum(b["frames"] for b in todo) / FPS
    cues = [{"kind": "whoosh", "t": b["start"]} for b in todo[1:]]
    sound = mix.build({"duration": seconds, "mood": "upbeat", "scenes": []}, mp3, cues, folder / "mix.wav")
    out = folder / "film.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(folder / "parts.txt"), "-i", str(sound), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)
    (folder / "film.srt").write_text(captions(words), encoding="utf-8")
    print(json.dumps({"status": "client_video", "scenes": len(todo), "seconds": round(seconds, 1)}))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["make", "check"])
    ap.add_argument("--name", default="")
    ap.add_argument("--spec", type=Path)
    ap.add_argument("--script", type=Path, required=True)
    ap.add_argument("--folder", type=Path, default=Path("work"))
    ap.add_argument("--minutes", type=int, default=0)
    a = ap.parse_args()
    text = " ".join(a.script.read_text(encoding="utf-8").split("\n")).strip()
    if a.action == "check":
        wrong = script_problems(text, a.minutes)
        print("\n".join(wrong) or "ok")
        raise SystemExit(bool(wrong))
    make(a.name, json.loads(a.spec.read_text(encoding="utf-8")), a.script.read_text(encoding="utf-8").strip(), a.folder)


if __name__ == "__main__":
    main()
