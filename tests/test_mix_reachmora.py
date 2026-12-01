"""ReachMora's mix in Goli videos (owner 2026-12-01): the whole mix at -14 LUFS, music silent on chapter cards."""
import subprocess

import numpy as np
import soundfile as sf

from golide_engine.edit import mix


def test_mix_follows_reachmora(tmp_path):
    sr = 48000
    t = np.arange(int(10 * sr)) / sr
    sf.write(tmp_path / "v.wav", (0.2 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 0.7 * t) > 0)).astype(np.float32), sr)
    edit = {"duration": 10.0, "format": "long", "title": "a leak", "scenes": [{"type": "chapter_card", "start": 4.0, "duration": 1.5}]}
    out = mix.build(edit, tmp_path / "v.wav", [{"kind": "whoosh", "t": 2}, {"kind": "count", "t": 6, "dur": 0.9}], tmp_path / "m.wav")
    r = subprocess.run(["ffmpeg", "-i", str(out), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    i = float([l for l in r.splitlines() if l.strip().startswith("I:")][-1].split()[1])
    assert abs(i + 14) < 1.0
    assert mix.chapter_mutes(edit) == [(4.0, 5.5)] and mix.mood_of(edit) == "tense"


def test_every_script_ends_with_follow_and_link():
    from golide_engine.engine.story import ensure_close
    out, added = ensure_close("A thing happened. Then more.", "short")
    assert "Follow" in out and "golidee.com" in out and len(added) == 2
    same, none = ensure_close(out, "short")
    assert same == out and none == []
