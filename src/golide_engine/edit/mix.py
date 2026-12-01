"""The sound mix of Goli videos, taken step by step from ReachMora's engine (owner 2026-12-01: "we are not modelling,
we are stealing their whole idea of how he does that one, because it's perfect"). vendor/reachmora/engine/audio.py
`build` and `loudness`, followed line by line:

1. the voice as it is (never processed), on the video's timeline;
2. the music: long videos play ReachMora's own arranged bed (`music_bed`, a mood, a texture change every 8 bars), cut
   to silence over each chapter card; Shorts keep their one track (owner: "shorts have one music"), same rules after;
3. the scene sounds from the video's own events, ReachMora's sounds and gains: whoosh on a cut (0.45), a boom where
   the music stops (0.6) and on a chapter card (0.4), steps under a walk (0.35 each, every 0.285 s), ticks while a
   number counts (0.35), pops, thuds, dings at 0.8 (a thud at 1.0), a faint room tone under everything;
4. the level lock: the gated voice is the reference; the music sits 17 dB under it and ducks 45% under speech on the
   speech's own envelope (3 Hz), fades in over 0.4 s and out over the last 1.2 s; the sounds sit 9 dB under and their
   peak never passes 70% of the voice's peak;
5. the whole mix to -14 LUFS (measured, one gain, a limiter at 0.84)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[3]
_RM = None


def rm():
    """ReachMora's audio module, loaded from the vendored kit as it is."""
    global _RM
    if _RM is None:
        spec = importlib.util.spec_from_file_location("reachmora_audio", ROOT / "vendor/reachmora/engine/audio.py")
        _RM = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_RM)
    return _RM


MOOD_WORDS = {
    "tense": ("hack", "leak", "breach", "risk", "danger", "lawsuit", "war", "crash", "fail", "scam", "warning"),
    "dramatic": ("dead", "died", "collapse", "billion", "fired", "shutdown", "secret", "scandal", "rise and fall"),
    "upbeat": ("free", "build", "launch", "new", "easy", "fast", "beat", "wins", "how to", "made"),
    "calm": ("explained", "guide", "learn", "simple", "like you're 5", "step by step"),
}


def mood_of(edit: dict) -> str:
    """ReachMora's story sets a mood; ours is read from the title and script (mystery when nothing fits)."""
    if edit.get("mood") in rm().MOODS:
        return edit["mood"]
    text = (str(edit.get("title", "")) + " " + str(edit.get("script", ""))[:600]).lower()
    best, hits = "mystery", 0
    for mood, words in MOOD_WORDS.items():
        n = sum(text.count(w) for w in words)
        if n > hits:
            best, hits = mood, n
    return best


def chapter_mutes(edit: dict) -> list[tuple[float, float]]:
    return [(float(s["start"]), float(s["start"]) + float(s["duration"])) for s in edit.get("scenes", [])
            if s.get("type") == "chapter_card"]


def scene_sounds(cues: list[dict], mutes: list[tuple[float, float]], N: int) -> np.ndarray:
    """ReachMora's sounds on our events, with its gains and its random pan."""
    R = rm()
    SR, place, rng = R.SR, R.place, R.rng
    sfx = np.zeros((N, 2))
    for (a, _b) in mutes:
        place(sfx, R.boom(), a, .6)
    for c in sorted(cues, key=lambda c: c["t"]):
        k, t = c.get("kind"), float(c["t"])
        if t < 0:
            continue
        if k == "whoosh":
            place(sfx, R.whoosh(.45), t - .3, .45, rng.uniform(-.3, .3))
        elif k == "count":                       # a number counting up: ticks for as long as it counts
            for i in range(int(float(c.get("dur", 0.9)) / .07)):
                place(sfx, R.tick(), t + .05 + i * .07, .35, .2)
        elif k == "step":
            place(sfx, R.step(), t, .35, -.4)
        elif k in ("impact", "thud"):
            place(sfx, R.thud(), t, 1.0, rng.uniform(-.3, .3))
        elif k == "pop":
            place(sfx, R.SFX["pop"](), t, .8, rng.uniform(-.3, .3))
        elif k in ("click", "tick"):
            place(sfx, R.tick(), t, .8, rng.uniform(-.3, .3))
        elif k in ("shimmer", "ding"):
            place(sfx, R.ding(), t, .8, rng.uniform(-.3, .3))
        elif k == "typing":
            place(sfx, R.scribble(), t, .8, rng.uniform(-.3, .3))
        elif k == "shutter":
            place(sfx, R.shutter(), t, .8, rng.uniform(-.3, .3))
        elif k == "paper":
            place(sfx, R.paper(), t, .8, rng.uniform(-.3, .3))
        elif k == "sting":
            place(sfx, R.sting(), t, .5)
        elif k == "boom":
            place(sfx, R.boom(), t, .4)
    sfx += (R.lp(rng.standard_normal(N), 400) * 0.003)[:, None]
    return sfx


def build(edit: dict, narration: Path, cues: list[dict], out: Path, track_wav: Path | None = None,
          music_db: float = -17.0, sfx_db: float = -9.0) -> Path:
    """The finished mix (wav, 48 kHz stereo) at -14 LUFS."""
    R = rm()
    SR, lp = R.SR, R.lp
    L = float(edit["duration"])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(narration), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    vx = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)
    N = int(L * SR) + SR
    voice = np.zeros((N, 2)); R.place(voice, vx[:N], 0.0)
    mutes = chapter_mutes(edit)
    if track_wav is not None:                    # a Short's one track; silent over a chapter card like the bed
        tr = subprocess.run(["ffmpeg", "-v", "error", "-i", str(track_wav), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                            capture_output=True, check=True).stdout
        data = np.frombuffer(tr, dtype=np.float32).reshape(-1, 2).astype(np.float64)
        music = np.zeros((N, 2)); music[:min(N, len(data))] = data[:N]
        for a, b in mutes:
            music[int(a * SR):int(b * SR)] = 0
    else:
        music = R.music_bed(L, mood_of(edit), mutes)[:N]
        if len(music) < N:
            music = np.pad(music, ((0, N - len(music)), (0, 0)))
    sfx = scene_sounds(cues, mutes, N)
    # ---- the level lock, as ReachMora's build does it (the voice itself is untouched)
    vm = np.abs(voice).mean(1); env = lp(vm, 6, 1)
    gate = env > np.percentile(env[env > 0], 40) * .5 if (env > 0).any() else env > 0
    vref = np.sqrt(np.mean(voice[gate] ** 2)) if gate.any() else .1
    live = np.abs(music).mean(1) > 1e-5
    mref = np.sqrt(np.mean(music[live] ** 2)) + 1e-9 if live.any() else 1.0
    music *= vref * 10 ** (music_db / 20) / mref
    speech = np.clip(env / (np.percentile(env[gate], 50) + 1e-9), 0, 1) if gate.any() else np.zeros(N)
    duck = 1 - .45 * lp(speech, 3, 1).clip(0, 1); music *= duck[:, None]
    tt = np.arange(N) / SR
    music *= np.minimum(1, tt / .4)[:, None] * np.clip((L - .2 - tt) / 1.2, 0, 1)[:, None]
    loud = np.abs(sfx).mean(1) > 1e-3
    srms = np.sqrt(np.mean(sfx[loud] ** 2)) + 1e-9 if loud.any() else 1.0
    sfx *= vref * 10 ** (sfx_db / 20) / srms
    vpk = np.abs(voice).max() + 1e-9; spk = np.abs(sfx).max()
    if spk > .7 * vpk:
        sfx *= .7 * vpk / spk
    mix = (voice + music + sfx)[:int(L * SR)]
    out.parent.mkdir(parents=True, exist_ok=True)
    rawp = out.with_name(out.stem + ".raw.wav")
    sf.write(str(rawp), mix.astype(np.float32), SR)
    R.loudness(str(rawp), str(out), -14.0)
    rawp.unlink(missing_ok=True)
    print(json.dumps({"status": "mix", "method": "reachmora", "music": "track" if track_wav else f"bed:{mood_of(edit)}",
                      "mutes": len(mutes), "sounds": len(cues)}))
    return out
