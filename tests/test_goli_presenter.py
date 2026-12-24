"""Owner 2026-12-24: "the voice isn't speaking, he is murmuring; the voice is speaking, he is quiet" and "gestures like a
normal person presenting... something not uplifting and something uplifting", standing, on Shorts and long videos."""
import json
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from golide_engine.edit import remote
from golide_engine.edit.compose import Composer
from golide_engine.edit.render import seen

ROOT = Path(__file__).resolve().parents[1]


def _voice(path, parts, rate=16000):
    x = np.concatenate([np.sin(np.arange(int(rate * s)) * 2 * np.pi * 220 / rate) * a for s, a in parts])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((x * 32000).astype("<i2").tobytes())
    return path


def _at(cues, t):
    return [c["value"] for c in cues if c["start"] <= t][-1]


def test_his_mouth_is_open_on_the_voice_and_shut_in_silence(tmp_path):
    wav = _voice(tmp_path / "v.wav", [(1.0, 0), (0.5, .8), (0.5, .25), (1.0, 0), (1.0, .8)])
    # Rhubarb's own read says "clenched teeth" all along: that is what looked like a shut mouth
    out = seen([{"start": 0.0, "value": "B"}, {"start": 3.5, "value": "E"}], wav)
    assert _at(out, 0.5) == "X" and _at(out, 2.5) == "X"
    assert _at(out, 1.25) in "CD" and _at(out, 1.75) in "H" and _at(out, 3.8) == "E"
    assert "B" not in {c["value"] for c in out}


def test_the_loudness_does_not_drift_over_a_long_voice(tmp_path):
    wav = _voice(tmp_path / "v.wav", [(200.0, 0), (1.0, .8), (1.0, 0)])
    out = seen([{"start": 0.0, "value": "C"}], wav)
    first = next(c["start"] for c in out if c["value"] in "HCD")
    assert abs(first - 200.0) < 0.1


def _act(text):
    src = (ROOT / "assets/edit/g3d/goli_live.js").read_text()
    part = lambda a, b: src[src.index(a):src.index(b)]
    js = (part("const rand =", "// the camera of the sprite") + part("const arm =", "const SEATED_ONLY")
          + part("const NEG =", "export async function mount")).replace("export ", "")
    words = [[round(i * 0.36, 2), round(i * 0.36 + .2, 2), w] for i, w in enumerate(text.split())]
    r = subprocess.run(["node", "-e", js + f"\nconst p=presenter({json.dumps(words)},17,{{}});console.log(JSON.stringify({{p,dur:Object.fromEntries(Object.entries(MOVES).map(([k,v])=>[k,v.dur]))}}))"],
                       capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    return d["p"], d["dur"]


@pytest.mark.skipif(not shutil.which("node"), reason="node")
def test_he_acts_out_good_and_bad_news_and_is_never_idle():
    good, _ = _act("We tested it for a week and it finally works, the results are amazing.")
    bad, _ = _act("The company lost all of its data and nobody could get it back.")
    assert good["moods"][0][2] > 0 and bad["moods"][0][2] < 0
    names = lambda p: [m["name"] for m in p["moves"]]
    assert {"cheer", "fist_pump"} & set(names(good)) and {"let_down", "stop", "big", "shake_no"} & set(names(bad))
    assert not {"cheer", "laugh", "fist_pump"} & set(names(bad))
    flipped, _ = _act("This is not easy.")
    assert flipped["moods"][0][2] < 0
    p, dur = _act(" ".join(["The team moved every part of the old program to a new machine and checked each line again."] * 6))
    ms = p["moves"]
    assert all(b["at"] - (a["at"] + dur[a["name"]]) < 1.6 for a, b in zip(ms, ms[1:]))      # hands never hang while he talks
    assert all(a["name"] != b["name"] for a, b in zip(ms, ms[1:])) and len(set(names(p))) >= 6


def test_a_long_video_has_the_live_goli_too_and_machines_load_only_what_they_film(tmp_path):
    edit = {"format": "long", "duration": 6.0, "live_studio": True,
            "captions": [{"start": 0, "end": 4, "words": [{"text": "Look", "at": 0.2}, {"text": "here.", "at": 0.6}], "keys": []}],
            "scenes": [{"type": "host", "start": 0.0, "duration": 6.0, "data": {"place": "side", "stands": True, "auto": True,
                        "poses": [{"pose": "talk", "at": 0}, {"pose": "explain", "at": 2}], "cues": [{"start": 0.2, "value": "C"}]}}]}
    out = Composer("long", outfit="royal").build(edit, tmp_path / "c")
    page = out.read_text()
    assert 'id="live-stand"' in page and "body-royal.webp" not in page
    plan = json.loads(page.split("plan: ", 1)[1].split("});", 1)[0])
    assert plan["stand"] and plan["moves"] == [] and plan["content"] == "side"
    remote.mark_span(out, 20, 40)
    assert "window.__span=[20.000,40.000]" in out.read_text()
