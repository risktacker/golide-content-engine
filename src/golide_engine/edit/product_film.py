"""A voiceless 20-second film of someone's product (owner 2026-12-23): the sample a new founder is sent.

Same writer, repos and gate as a video's scenes (scene_writer.py), one continuous beat, no voice: the music is made
first so the pictures can land on its beats, and the sounds come from what the writer says happens on screen.

    prepare   films/<name>.json -> scenes.json, music.mp3
    finish    the writer's picture + its cues + the music -> film.mp4 at -14 LUFS
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .mix import rm, scene_sounds

BEAT = "b000000"
SIZE, BOX, FPS = [1920, 1080], [96, 60, 1824, 1020], 30


LEAD_BARS = 2                # quiet bars before the drums: the bed itself holds them back for 8 bars, 17 s of a 20 s film


def beats_of(seconds: float, mood: str) -> tuple[list[float], float]:
    """Every beat, and the moment the drums come in, from the bed's own tempo."""
    beat = 60 / rm().MOODS[mood]["bpm"]
    return [round(k * beat, 2) for k in range(int(seconds / beat) + 1)], round(LEAD_BARS * 4 * beat, 2)


def music(seconds: float, mood: str) -> np.ndarray:
    R = rm()
    n, skip = int(seconds * R.SR), (8 - LEAD_BARS) * 4 * 60 / R.MOODS[mood]["bpm"]
    bed = R.music_bed(skip + seconds, mood, [])[int(skip * R.SR):][:n]
    bed = np.pad(bed, ((0, n - len(bed)), (0, 0)))
    t = np.arange(n) / R.SR
    return bed * np.minimum(1, t / .05)[:, None] * np.clip((seconds - t) / 1.0, 0, 1)[:, None]


def prepare(spec: dict, folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    seconds = float(spec.get("seconds", 20))
    mood = spec.get("mood", "upbeat")
    bed = music(seconds, mood)
    beats, drums = beats_of(seconds, mood)
    wav = folder / "music.wav"
    sf.write(str(wav), bed.astype(np.float32), rm().SR)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-b:a", "160k", str(folder / "music.mp3")], check=True)
    facts = [str(f) for f in spec["facts"]]
    data = {"product": spec["product"], "site": spec["site"], "pictures": spec.get("pictures", []), "facts": facts,
            "size": SIZE, "content_box": BOX, "fps": FPS, "beats_at": beats, "drums_at": drums,
            "beats": [{"id": BEAT, "start": 0.0, "seconds": seconds, "frames": round(seconds * FPS),
                       "said": " ".join([spec["product"], spec["site"], *facts])}]}
    (folder / "scenes.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return data


def mix(bed: np.ndarray, cues: list[dict], out: Path) -> Path:
    """Music and sounds with no voice to follow: the sounds sit 4 dB over the music, the music dips a little under each."""
    R = rm()
    n = len(bed)
    level = lambda x: float(np.sqrt(np.mean(x[np.abs(x).mean(1) > 1e-3] ** 2))) if (np.abs(x).mean(1) > 1e-3).any() else 1.0
    sounds = scene_sounds([c for c in cues if 0 <= float(c["t"]) < n / R.SR - .2], [], n)[:n]
    bed = bed * (0.1 / level(bed))
    sounds = sounds * (0.158 / level(sounds))
    peak = np.abs(sounds).max()
    if peak > .7:
        sounds *= .7 / peak
    under = np.clip(R.lp(np.abs(sounds).mean(1), 6, 1) / .1, 0, 1)
    raw = out.with_suffix(".raw.wav")
    sf.write(str(raw), (bed * (1 - .3 * under)[:, None] + sounds).astype(np.float32), R.SR)
    R.loudness(str(raw), str(out), -14.0)
    raw.unlink(missing_ok=True)
    return out


def finish(folder: Path, out: Path) -> None:
    bed, _ = sf.read(str(folder / "music.wav"), always_2d=True)
    cues = json.loads((folder / "cues.json").read_text(encoding="utf-8"))
    wav = mix(bed, cues, folder / "mix.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(folder / f"{BEAT}.mp4"), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["prepare", "finish"])
    ap.add_argument("--spec", type=Path)
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.action == "prepare":
        d = prepare(json.loads(a.spec.read_text(encoding="utf-8")), a.folder)
        print(json.dumps({"frames": d["beats"][0]["frames"], "beats_at": d["beats_at"]}))
    else:
        finish(a.folder, a.out)


if __name__ == "__main__":
    main()
