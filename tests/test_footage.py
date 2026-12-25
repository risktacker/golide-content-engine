"""His own video, edited (owner 2026-12-25): what stays, how long, on which frame, in which light."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from golide_engine.edit import footage as F

ROOT = Path(__file__).resolve().parents[1]


def talk(rows, gap=0.3, pace=0.3):
    """Words with times from sentences; a number between them is a silence."""
    out, t = [], 0.5
    for row in rows:
        if isinstance(row, (int, float)):
            t += row
            continue
        for w in row.split():
            out.append({"word": w, "start": round(t, 3), "end": round(t + pace - .05, 3)})
            t += pace
        t += gap
    return out, t + 1.0


def test_a_repeated_take_and_dead_air_go_and_no_word_changes():
    words, total = talk(["Today I will show you", 1.5, "Today I will show you the new camera.", 4.0, "It is small and it is fast."])
    pieces, keep = F.choose(words, 88, total, None)
    said = [w["word"] for w in F.moved_words(words, pieces)]
    assert " ".join(said) == "Today I will show you the new camera. It is small and it is fast."
    seconds = sum(b - a for a, b in pieces) / F.FPS
    assert seconds < total - 6
    new = F.moved_words(words, pieces)
    assert all(b["start"] >= a["end"] - 0.02 for a, b in zip(new, new[1:]))
    assert max(b["start"] - a["end"] for a, b in zip(new, new[1:])) <= F.BEFORE + F.AFTER + 0.08       # the 4 seconds are gone


def test_it_always_fits_whole_points_go_first_and_the_ends_stay():
    rows = [f"Sentence number {i} says one thing about the matter here." for i in range(60)]
    words, total = talk(rows)
    ask = lambda *a: {"mistakes": [], "weakest": [{"first": 0, "last": 5}, {"first": 20, "last": 39}]}
    pieces, keep = F.choose(words, 88, total, ask)
    assert sum(b - a for a, b in pieces) / F.FPS <= 88
    assert keep[0] == 0 and keep[-1] == 59 and 3 not in keep and 25 not in keep and keep == sorted(keep)
    silly = lambda *a: {"mistakes": list(range(59)), "weakest": []}       # a wild answer never empties the video
    assert len(F.choose(words, 9999, total, silly)[1]) == 60


def test_a_silent_screen_action_is_kept_but_not_for_ever():
    words, total = talk(["Now watch this happen.", 20, "That is how it works."])
    still = sum(b - a for a, b in F.choose(words, 88, total, None)[0])
    shown = sum(b - a for a, b in F.choose(words, 88, total, None, lambda a, b: True)[0])
    assert 0.8 * F.DEMO * F.FPS < shown - still <= F.DEMO * F.FPS + 2


def test_sound_and_picture_are_cut_on_the_same_frame():
    raw = np.ones(F.SR * 10, dtype=np.float32)
    out = F.cut_sound(raw, [(0, 31), (100, 160)])
    assert len(out) == 91 * F.SPF and out[0] == 0 and out[31 * F.SPF] == 0 and out[F.SPF * 10] == 1
    words, _ = talk(["one two three four five six seven eight nine ten."] * 3)
    todo = F.beats(words, 400)
    assert sum(b["frames"] for b in todo) == 400


def test_the_grade_helps_a_dull_picture_and_leaves_a_good_one_and_skin_alone():
    rng = np.random.default_rng(1)
    dull = np.clip(rng.normal(85, 14, (120, 200, 3)) * [1.18, 1.0, .86], 0, 255).astype(np.uint8)     # BGR: blue cast, flat
    g = F.grade([dull])
    assert g["gain"][0] > 1.02 and g["gain"][2] < .99 and g["gamma"] < 1 and all(.9 <= x <= 1.12 for x in g["gain"])
    good = np.linspace(4, 250, 120 * 200 * 3).reshape(120, 200, 3).astype(np.uint8)
    h = F.grade([good])
    assert abs(h["gamma"] - 1) < .15 and h["white"] > .95


def test_sound_notes_are_known_sounds_inside_their_scene():
    todo = [{"id": "b000000", "start": 0.0, "seconds": 5.0}, {"id": "b000500", "start": 5.0, "seconds": 4.0}]
    notes = {"b000000": [{"kind": "whoosh", "at": 1}, {"kind": "airhorn", "at": 2}, {"kind": "pop", "at": 1.05}, {"kind": "pop", "at": 99}],
             "b000500": [{"kind": "count", "at": 1, "dur": 50}, {"at": 3}]}
    assert F.sounds(todo, notes) == [{"kind": "whoosh", "t": 1.0}, {"kind": "count", "t": 6.0, "dur": 2.0}]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
@pytest.mark.parametrize("fmt", ["short", "long"])
def test_his_video_from_upload_to_finished_file(tmp_path, monkeypatch, fmt):
    """The whole road with a stand-in for the writers: exact length, right size, sound, cover, and one clip handed over a scene."""
    pytest.importorskip("cv2"); pytest.importorskip("soundfile"); data = pytest.importorskip("skimage.data")
    import cv2
    from golide_engine.edit import mix, scene_writer
    try:
        mix.rm()
    except ImportError as e:
        pytest.skip(str(e))
    him = tmp_path / "him.png"
    cv2.imwrite(str(him), cv2.cvtColor(data.astronaut(), cv2.COLOR_RGB2BGR))
    src = tmp_path / "phone.mov"                       # 25 pictures a second, wide, his face to the left, then a screen
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "18", "-i", str(him), "-f", "lavfi", "-t", "8", "-i", "testsrc=s=1280x720:r=25",
                    "-f", "lavfi", "-t", "26", "-i", "sine=300:r=44100", "-filter_complex",
                    "[0]scale=720:720,pad=1280:720:60:0:color=0x445566,eq=contrast=.7:brightness=-.05,fps=25,format=yuv420p,setsar=1[a];"
                    "[1]format=yuv420p,setsar=1[b];[a][b]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "ultrafast", str(src)], check=True)
    from golide_engine.goclip.clip import Word
    words, _ = talk(["Hello, this is my own video about the moon.", 3, "It is far away and we went there in 1969.", "Then we came back home with rocks.",
                     2, "Now look at my screen here for the rest.", "That is all, see you soon."])
    kept, heavy = tmp_path / "kept", tmp_path / "heavy"
    cut = F.plan_cut(src, kept, fmt, None, lambda wav, folder: [Word(w["start"], w["end"], w["word"]) for w in words])
    assert cut["seconds"] < 22 and "1969." in cut["script"]
    store: dict = {}
    monkeypatch.setattr(scene_writer, "put", lambda job, name, d, kind="": store.__setitem__(name, d))
    monkeypatch.setattr(scene_writer, "get", lambda job, name: store.get(name) if name[0] == "b" else None)
    monkeypatch.setattr(scene_writer, "drop", lambda job, names: [store.pop(n, None) for n in names])

    def writer(job, parts):                            # each scene is his picture, a frame short like a real render can be
        assert json.loads(store["job.json"])["brief"] == "footage-edit-brief"
        for name in [n for n in store if n.startswith("footage-")]:
            store[name.removeprefix("footage-")] = store[name]
            store[name.removeprefix("footage-").replace(".mp4", ".json")] = b'[{"kind": "pop", "at": 0.5}]'
    monkeypatch.setattr(scene_writer, "start", writer)
    monkeypatch.setattr(scene_writer.time, "sleep", lambda s: None)
    video = tmp_path / "build" / "video.mp4"
    done = F.picture("golide-external-t", "The moon", fmt, src, kept, heavy, video)
    from golide_engine.edit.scene_writer import frames_of
    assert frames_of(video) == round(cut["seconds"] * 30) and done["sounds"] == done["scenes"]
    info = F.look_at(video)
    assert (info["w"], info["h"]) == F.SIZE[fmt] and not [n for n in store if n.startswith("footage-")]
    todo = json.loads((kept / "beats.json").read_text())
    assert any(b["face"] for b in todo) and any(b["screen"] for b in todo)
    if fmt == "short":
        assert video.with_name("video-cover.jpg").exists()
        first = todo[0]["face"][1]
        assert .3 < first["x"] < .7                    # followed: he stands in the middle of the phone
    else:
        assert list((kept / "stills").glob("him-*.png"))


def test_the_writers_get_his_brief_kit_and_only_their_own_clips(tmp_path):
    flow = (ROOT / ".github/workflows/scene-edit.yml").read_text(encoding="utf-8")
    assert "BRIEF=footage-edit-brief" in flow and "remotion/footage/*.tsx" in flow
    brief = (ROOT / "config/footage-edit-brief.md").read_text(encoding="utf-8")
    assert "no mascot" in brief and "repos/video-shotcraft" in brief
    beats = [{"id": f"b{i:06d}", "said": "x"} for i in range(3)]
    (tmp_path / "job.json").write_text(json.dumps({"brief": "footage-edit-brief", "beats": beats, "todo": [b["id"] for b in beats]}))
    for b in beats:
        (tmp_path / f"footage-{b['id']}.mp4").write_bytes(b"x")
    from golide_engine.edit import scene_writer
    import unittest.mock as m
    with m.patch.object(scene_writer, "cards", lambda n, repo: [[]] * n):
        scene_writer.main(["split", "--folder", str(tmp_path), "--part", "1", "--parts", "2"])
    assert [p.name for p in tmp_path.glob("footage-*")] == ["footage-b000002.mp4"]


def test_production_takes_the_cut_as_script_voice_and_captions(tmp_path):
    pytest.importorskip("soundfile")
    import soundfile as sf
    from golide_engine.orchestration import production
    from golide_engine.orchestration.voice_reset import reset_if_recording_changed
    cls = next(c for c in vars(production).values() if isinstance(c, type) and hasattr(c, "_own_footage"))
    service, work = object.__new__(cls), tmp_path / "productions" / "x"
    service.root = tmp_path
    kept = work / "footage"
    kept.mkdir(parents=True)
    said = "This is my own video and it has more than eight words. Thank you."
    (kept / "cut.json").write_text(json.dumps({"script": said}))
    (kept / "words.json").write_text(json.dumps([{"word": w, "start": i * .3, "end": i * .3 + .2} for i, w in enumerate(said.split())]))
    sf.write(str(kept / "voice.wav"), np.zeros(F.SR * 5), F.SR)
    spec = {"format": "short", "external": {"video_ref": "r2://temp/goclip/source/a.mov", "script": ""}}
    out = service._own_footage(spec, "r2://temp/goclip/source/a.mov", work, "x", None, "m")
    assert out["external"]["script"] == said and out["video_style"] == "footage" and spec["external"]["script"] == ""
    for name in ("script.txt", "scene-plan.json", "narration-owner.wav", "timed-words-owner.json"):
        assert (work / name).exists()

    class DB:
        def rows(self, *a): return []
        def execute(self, *a): raise AssertionError("his cut was thrown away as a changed recording")
    assert not reset_if_recording_changed(DB(), tmp_path, "x", work, out["owner_voice_media_ref"])


def test_the_scene_gate_reads_faces_and_leaves_his_own_words_alone():
    import importlib.util
    pytest.importorskip("cv2")
    spec = importlib.util.spec_from_file_location("check_scenes", ROOT / "tools/check_scenes.py")
    gate = importlib.util.module_from_spec(spec); spec.loader.exec_module(gate)
    face = (400, 200, 200, 260)
    assert gate.on_face(face, 380, 300, 620, 360) and not gate.on_face(face, 620, 300, 900, 360) and not gate.on_face(face, 380, 470, 620, 540)
