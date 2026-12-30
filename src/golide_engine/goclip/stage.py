"""The shared screen of the owner's own clips (owner 2026-12-30, David's podcast: "it removes the picture of the person talking and the whole essence of voice
tracking is to show who was talking"). The engine knows who talks and where his face is (`camera`); Claude says which layout from when (stage.json); this file
checks it, puts the captions on the seam and keeps every effect under the voice.

  check <workspace>      what is wrong with stage.json, for the editor to fix (tools/claude_edit.sh CHECK)
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

SEAM = {"full": 1285, "share": 835, "big": 640}      # the middle of the captions in each layout (remotion/goclip/own.tsx)
FULL_MOST, FULL_SHARE = 6.0, 0.5


def camera(segment: Path, seen: dict | None = None, voice: bool = True) -> dict:
    """{width, height, shots: [{from, to, h, path: [[t, x, y]]}]}: the one who talks in every stretch, from the uncropped picture; no `path` where nobody is.
    voice False (Free): one person, the one seen most, not whoever talks."""
    from . import talkers as T
    seen = seen or T.read(segment)
    tracks, cuts, info, talking = (seen[k] for k in ("tracks", "cuts", "info", "talking"))
    length, step = info["duration"], 0.2
    if not voice:
        talking = [None] * len(talking)
    rows = []
    for c, q in enumerate(talking):
        t = c * step
        if q is None:                                    # nobody's mouth goes with the voice: the biggest face of the shot
            q = max((o for o in tracks if o.shot == T.shot_at(cuts, t) and o.at(t)), key=lambda o: o.size, default=None)
        shot = T.shot_at(cuts, t)
        if rows and rows[-1]["who"] is q and rows[-1]["shot"] == shot:
            rows[-1]["to"] = t + step
        else:
            rows.append({"from": cuts[shot] if rows and rows[-1]["shot"] != shot else t, "to": t + step, "who": q, "shot": shot})
    kept: list[dict] = []
    for r in rows:                                       # a face lost for a moment is no change of picture
        if kept and kept[-1]["shot"] == r["shot"] and r["to"] - r["from"] < 0.8:
            kept[-1]["to"] = r["to"]
        else:
            kept.append(r)
    for a, b in zip(kept, kept[1:]):
        a["to"] = b["from"]
    kept[0]["from"], kept[-1]["to"] = 0.0, length
    out = []
    for r in kept:
        shot = {"from": round(float(r["from"]), 3), "to": round(float(r["to"]), 3)}
        if r["who"] is not None:
            q, ts = r["who"], [r["from"] + .5 * k for k in range(int((r["to"] - r["from"]) / .5) + 1)] + [r["to"]]
            where = [q.at(t) or min(q.seen, key=lambda s: abs(s[0] - t)) for t in ts]
            path = T._ease([(s[1], s[2], 0.0, 0.0) for s in where], 0.18 * q.size, 0.3)
            shot |= {"h": round(float(q.size), 1), "path": [[round(float(t), 2), round(float(p[0]), 1), round(float(p[1]), 1)] for t, p in zip(ts, path)]}
        out.append(shot)
    return {"width": int(info["width"]), "height": int(info["height"]), "shots": out}


def wrong(told, length: float) -> list[str]:
    turns = told.get("turns") if isinstance(told, dict) else None
    if not isinstance(turns, list) or not turns or not all(isinstance(t, dict) and isinstance(t.get("from"), (int, float)) and t.get("mode") in SEAM for t in turns):
        return ['stage.json needs {"turns": [{"from": seconds, "mode": "full" | "share" | "big"}]}']
    out, at = [], [float(t["from"]) for t in turns]
    if at[0] != 0 or at != sorted(at) or at[-1] >= length:
        out.append("the turns start at 0, go forward and end inside the clip")
    ends, full = at[1:] + [length], 0.0
    for t, a, z in zip(turns, at, ends):
        if z - a < 1.2:
            out.append(f"the layout at {a:.1f} s stands only {z - a:.1f} s: 1.2 s at least")
        if t["mode"] == "full":
            full += z - a
            if z - a > FULL_MOST:
                out.append(f"from {a:.1f} s only the talker is seen for {z - a:.1f} s: bring a picture under him within {FULL_MOST:.0f} s")
    if full > FULL_SHARE * length:
        out.append(f"{full:.0f} of {length:.0f} s show only the talker: at least half of the clip has a picture under him")
    if len({t["mode"] for t in turns}) < 2:
        out.append("one layout for the whole clip: change it where the words change")
    return out


def for_captions(told: dict) -> dict:
    """What the caption layer needs of the stage: where the line stands from when, and no captions while the hook stands there."""
    hook = told.get("hook") or {}
    return {"places": [{"from": round(float(t["from"]), 3), "y": SEAM[t["mode"]]} for t in told["turns"]],
            "without": [{"from": 0, "to": round(float(hook["to"]) + .25, 3)}]      # the hook has faded before the first caption comes
            if hook.get("lines") and hook.get("to") else []}


def clean_sound(edit: Path, clip: Path, out: Path, under: float = 12.0, loud: float = -14.0) -> bool:
    """The edit's sound with every effect at least `under` dB below the voice, always (owner 2026-12-30: a whoosh swallowed the word "public").
    What the edit added is what is left when the clip's own sound is taken away; False when that cannot be read, and the edit keeps its sound."""
    import numpy as np
    rate = 48000

    def read(path: Path):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(rate), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.float32).reshape(-1, 2)
    voice, mixed = read(clip), read(edit)
    n = min(len(voice), len(mixed))
    if n < rate:
        return False
    a, b = voice[:n].mean(axis=1), mixed[:n].mean(axis=1)
    size = 1 << (2 * n - 1).bit_length()
    near = np.fft.irfft(np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size)), size)
    reach = rate // 5
    lag = int(np.argmax(np.concatenate([near[-reach:], near[:reach]]))) - reach
    mixed = np.roll(mixed[:n], -lag, axis=0); voice = voice[:n]
    b = mixed.mean(axis=1)
    gain = float(a @ b / max(1e-9, a @ a))
    if gain < .2 or np.corrcoef(a, b)[0, 1] < .5:
        return False
    added = mixed / gain - voice
    hop = rate // 50
    k = n // hop
    power = lambda x: np.sqrt((x[:k * hop].reshape(k, -1) ** 2).mean(axis=1) + 1e-12)
    wide = lambda x, m: np.sqrt(np.convolve(x ** 2, np.ones(m) / m, "same"))
    his, theirs = wide(power(voice), 9), power(added)
    said = his > .12 * np.percentile(his, 90)
    # in a pause an effect may be heard, still no louder than 12 dB under his usual voice
    most = np.where(said, his, float(np.sqrt((his[said] ** 2).mean())) if said.any() else .05) * 10 ** (-under / 20)
    turn = np.minimum(1, most / np.maximum(theirs, 1e-6))
    turn = np.array([turn[max(0, i - 2):i + 3].min() for i in range(k)])
    env = np.interp(np.arange(n), np.arange(k) * hop + hop / 2, turn)[:, None]
    sound = out.with_suffix(".f32")
    sound.write_bytes((voice + added * env).astype(np.float32).tobytes())
    try:
        form = ["-f", "f32le", "-ar", str(rate), "-ac", "2", "-i", str(sound)]
        said_ = subprocess.run(["ffmpeg", "-hide_banner", *form, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
        level = float(said_.rsplit("I:", 1)[1].split("LUFS")[0])
        lift = max(-12.0, min(14.0, loud - level))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(edit), *form, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", f"volume={lift:.2f}dB,alimiter=limit=0.89:level=false", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", "-movflags", "+faststart", str(out)], check=True)
    finally:
        sound.unlink(missing_ok=True)
    print(json.dumps({"goclip_sound": {"effects_turned_down": int((turn < .7).sum()), "lift_db": round(lift, 1)}}), flush=True)
    return True


def main() -> None:
    import sys
    ws = Path(sys.argv[2])
    if not (ws / "src/camera.json").exists():
        return
    length = json.loads((ws / "clip.json").read_text(encoding="utf-8"))["duration"]
    try:
        found = wrong(json.loads((ws / "src/stage.json").read_text(encoding="utf-8")), length)
    except (OSError, ValueError):
        found = ["src/stage.json is missing or is not JSON"]
    code = "".join(f.read_text(encoding="utf-8", errors="ignore") for f in (ws / "src").rglob("*.tsx") if "goclip" not in f.parts and "library" not in f.parts)
    if "<Stage" not in code:
        found.append("the edit is not built on Stage (src/goclip/own.tsx): whoever talks must stay on the screen")
    if not (ws / "out/final.mp4").exists():
        found.append("out/final.mp4 is missing")
    print("\n".join(found) or "The screen is right.")
    if found:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
