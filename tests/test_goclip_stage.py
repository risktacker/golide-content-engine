"""The shared screen: whoever talks never leaves the picture, and no effect covers a word (owner 30 Dec 2026)."""
import subprocess
import wave

import numpy as np

from golide_engine.goclip import caption_layer, stage, talkers


def test_what_claude_says_about_the_screen_is_checked():
    good = {"turns": [{"from": 0, "mode": "share"}, {"from": 5, "mode": "full"}, {"from": 8, "mode": "big"}, {"from": 12, "mode": "share"}]}
    assert stage.wrong(good, 20) == []
    assert "stage.json needs" in stage.wrong({"turns": [{"from": 0, "mode": "graphic"}]}, 20)[0]       # there is no layout without him
    assert any("only the talker" in w for w in stage.wrong({"turns": [{"from": 0, "mode": "share"}, {"from": 4, "mode": "full"}]}, 20))
    assert any("one layout" in w for w in stage.wrong({"turns": [{"from": 0, "mode": "share"}]}, 20))
    assert any("1.2 s" in w for w in stage.wrong({"turns": [{"from": 0, "mode": "share"}, {"from": 5, "mode": "big"}, {"from": 5.5, "mode": "share"}]}, 20))


def test_the_captions_travel_on_the_seam_and_wait_for_the_hook():
    told = {"turns": [{"from": 0, "mode": "share"}, {"from": 5, "mode": "full"}], "hook": {"lines": ["a", "b"], "to": 2.2}}
    got = caption_layer.layer([], 20, stage.for_captions(told))
    assert got["places"] == [{"from": 0.0, "y": 835}, {"from": 5.0, "y": 1285}] and got["without"] == [{"from": 0.0, "to": 2.45}]
    assert "places" not in caption_layer.layer([], 20, {})


def test_the_camera_shows_the_one_who_talks(monkeypatch):
    a, b = talkers.Track(0, room=(0, 0, 960, 1080)), talkers.Track(1, room=(0, 0, 1920, 1080))
    a.seen = [(t * .2, 500, 400, 300) for t in range(25)]; b.seen = [(5 + t * .2, 1200, 420, 280) for t in range(25)]
    monkeypatch.setattr(talkers, "follow", lambda _: ([a, b], [0.0, 5.0], [], {"width": 1920, "height": 1080, "fps": 30, "duration": 12.0}))
    monkeypatch.setattr(talkers, "loudness", lambda _: [1.0] * 120)
    monkeypatch.setattr(talkers, "talker_at", lambda *_: [a] * 25 + [b] * 25 + [None] * 11)
    got = stage.camera(None)["shots"]
    assert [(s["from"], s["to"]) for s in got] == [(0.0, 5.0), (5.0, 12.0)] or [s.get("h") for s in got] == [300, 280, None]
    assert got[0]["path"][0][1:] == [500, 400] and got[1]["path"][0][1:] == [1200, 420]


def sound(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def test_an_effect_on_a_word_is_turned_down_and_the_voice_stays(tmp_path):
    rng, n = np.random.default_rng(2), 48000 * 4
    t = np.arange(n) / 48000
    voice = .1 * np.sin(2 * np.pi * 180 * t + 3 * np.sin(2 * np.pi * 3 * t)) * (1 + .4 * np.sin(2 * np.pi * 4 * t))
    whoosh = np.zeros(n); whoosh[48000:60000] = .3 * rng.standard_normal(12000)
    sound(tmp_path / "v.wav", voice); sound(tmp_path / "m.wav", voice + whoosh)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=64x64:d=4", "-i", str(tmp_path / "m.wav"), "-shortest", "-c:a", "pcm_s16le", str(tmp_path / "m.mkv")], check=True)
    assert stage.clean_sound(tmp_path / "m.mkv", tmp_path / "v.wav", tmp_path / "o.mp4")
    raw = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "o.mp4"), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    late = max(range(-600, 601), key=lambda k: float(voice[90000:150000] @ raw[90000 + k:150000 + k]))      # the limiter looks 5 ms ahead
    x, y = voice[50000:58000], raw[50000 + late:58000 + late]
    g = (voice[90000:150000] @ raw[90000 + late:150000 + late]) / (voice[90000:150000] @ voice[90000:150000])
    assert 10 * np.log10(((y - g * x) ** 2).mean() / ((g * x) ** 2).mean()) < -9


def test_a_graphic_that_would_cover_him_goes_under_him():
    from golide_engine.goclip import library_edit as L
    path = [[0, 500, 400], [10, 500, 400]]
    plan = {"captions": [], "duration": 20, "camera": {"shots": [{"from": 0, "to": 10, "h": 300, "path": path}, {"from": 10, "to": 20}]}, "scenes": [
        {"from": 0, "to": 3, "shot": "plain"}, {"from": 3, "to": 6, "shot": "slam", "block": {"items": [{"text": "", "at": 3.4}]}}, {"from": 6, "to": 8, "shot": "snap", "block": {"items": [{"text": "Apple", "at": 6.2}]}},
        {"from": 8, "to": 10, "shot": "chips", "block": {"items": [{"text": "one", "at": 8.2}]}}, {"from": 12, "to": 15, "shot": "slam", "block": {"items": [{"text": "", "at": 12.4}]}}]}
    made = L.on_stage(plan)["scenes"]
    assert [bool(s.get("stage")) for s in made] == [False, True, True, False, False]       # chips leave his face free; at 12 s nobody is filmed
    assert [bool(s.get("grow")) for s in made] == [False, True, False, False, False]
    got = caption_layer.of_plan({**plan, "scenes": made})
    assert got["cards"] == [{"from": 3.0, "to": 6.0, "y": 640}, {"from": 6.0, "to": 8.0, "y": 640}]


def test_free_follows_one_person_and_the_paid_plans_who_talks():
    a, b = talkers.Track(0, room=(0, 0, 960, 1080)), talkers.Track(0, room=(960, 0, 960, 1080))
    a.seen = [(t * .2, 500, 400, 320) for t in range(50)]; b.seen = [(t * .2, 1400, 420, 280) for t in range(50)]
    seen = {"tracks": [a, b], "cuts": [0.0], "heats": [], "info": {"width": 1920, "height": 1080, "duration": 10.0}, "talking": [a] * 25 + [b] * 25}
    assert [s["h"] for s in stage.camera(None, seen, True)["shots"]] == [320, 280]
    assert [s["h"] for s in stage.camera(None, seen, False)["shots"]] == [320]
