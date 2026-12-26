"""Written scenes (owner 2026-12-22): whole sentences, real proof untouched, one Goli beside them, no fallback."""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from golide_engine.edit import scene_writer as sw

ROOT = Path(__file__).resolve().parents[1]


class _Line:
    def __init__(self, text, start, end):
        self.text, self.start, self.end, self.words = text, start, end, []


def _edit():
    sc = lambda t, s, d, **data: {"type": t, "start": s, "duration": d, "data": data}
    return {"format": "long", "story_ends": False, "scenes": [
        sc("host", 0, 3, place="studio"), sc("host", 3, 2, place="studio"), sc("quote_card", 5, 3, quote="Real words"),
        sc("host", 5, 3, place="side"), sc("browser_shot", 8, 3), sc("host", 8, 3, place="side"), sc("metaphor", 11, 5, kind="scales"),
        sc("host", 40, 4, place="studio")]}, \
        [_Line("The opening.", 0, 3), _Line("It can listen and", 3, 5), _Line("talk to you.", 5, 8), _Line("See the page.", 8, 11),
         _Line("One weighs more.", 11, 16), _Line("The close.", 40, 44)]


WORDS = [{"word": w, "start": t, "end": t + .2} for w, t in (("It", 3.0), ("can", 3.4), ("talk", 5.1), ("weighs", 12.0))]


def test_everything_but_real_proof_and_golis_moments_is_written():
    e, lines = _edit()
    got = sw.beats(e, lines, WORDS)
    assert [(b["start"], b["seconds"]) for b in got] == [(3.0, 5.0), (11.0, 5.0)]
    assert got[0]["words"] == [{"w": "It", "at": 0.0}, {"w": "can", "at": 0.4}, {"w": "talk", "at": 2.1}]
    assert got[0]["storyboard"] == [{"type": "quote_card", "quote": "Real words"}] and got[0]["frames"] == 150
    assert [s["type"] for s in e["scenes"] if s["type"] == "browser_shot"] == ["browser_shot"]


def test_scenes_go_in_full_frame_with_one_goli_beside(monkeypatch, tmp_path):
    e, lines = _edit()
    made = sw.beats(e, lines, WORDS)
    monkeypatch.setattr(sw, "frames_of", lambda clip: 150)
    clips = {b["id"]: tmp_path / f"{b['id']}.mp4" for b in made}
    assert sw.apply(e, made, clips, [{"start": 1.0, "value": "A"}, {"start": 9.0, "value": "B"}]) == 2
    written = [s for s in e["scenes"] if s["data"].get("written")]
    assert len(written) == 2 and all(s["data"]["full"] and s["in"] == "cut" for s in written)
    side = [s for s in e["scenes"] if s["type"] == "host" and s["data"]["place"] == "side"]
    # one Goli stands from 3 to 16, through the real page too: it is on the same light stage
    assert [(s["start"], s["duration"], bool(s["data"].get("stands"))) for s in side] == [(3.0, 13.0, True)]
    assert side[0]["data"]["cues"] == [{"start": 6.0, "value": "B"}]
    from golide_engine.edit.shotkit import goli_share
    assert goli_share(e) < 0.2


def test_a_missing_or_short_scene_stops_the_video(monkeypatch, tmp_path):
    e, lines = _edit()
    made = sw.beats(e, lines, WORDS)
    with pytest.raises(RuntimeError, match="not made without them"):
        sw.apply(e, made, {}, [])
    monkeypatch.setattr(sw, "frames_of", lambda clip: 100)
    with pytest.raises(RuntimeError, match="too short"):
        sw.apply(e, made, {b["id"]: tmp_path / "x.mp4" for b in made}, [])


def test_finished_scenes_are_kept_and_only_the_missing_are_asked(monkeypatch, tmp_path):
    store, started = {}, []
    payload = {"beats": [{"id": f"b{i}", "said": ""} for i in range(14)]}
    job = sw.job_of("vid", payload)
    store[(job, "b0.mp4")] = b"done"
    monkeypatch.setattr(sw, "put", lambda j, n, d, k="": store.__setitem__((j, n), d))
    monkeypatch.setattr(sw, "get", lambda j, n: store.get((j, n)))

    def start(j, parts):
        started.append(parts)
        for b in json.loads(store[(j, "job.json")])["todo"]:
            store[(j, f"{b}.mp4")] = b"new"
    monkeypatch.setattr(sw, "start", start)
    voice = tmp_path / "v.mp3"
    voice.write_bytes(b"v")
    clips = sw.write("vid", payload, voice, tmp_path / "w", poll_seconds=0)
    assert len(clips) == 14 and started == [2] and "b0" not in json.loads(store[(job, "job.json")])["todo"]
    monkeypatch.setattr(sw, "start", lambda j, parts: pytest.fail("nothing is written twice"))
    sw.write("vid", payload, voice, tmp_path / "w2", poll_seconds=0)


def test_a_stopped_writer_stops_the_video(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(sw, "put", lambda j, n, d, k="": store.__setitem__(n, d))
    monkeypatch.setattr(sw, "get", lambda j, n: store.get(n))
    monkeypatch.setattr(sw, "start", lambda j, p: store.__setitem__("failed.json", b'{"error": "limit"}'))
    voice = tmp_path / "v.mp3"
    voice.write_bytes(b"v")
    with pytest.raises(RuntimeError, match="limit"):
        sw.write("vid", {"beats": [{"id": "b1"}]}, voice, tmp_path, poll_seconds=0)


def test_two_writers_never_hold_the_same_recipe_card(tmp_path):
    for group, n in (("camera", 5), ("data", 4)):
        (tmp_path / "references/shots" / group).mkdir(parents=True)
        for i in range(n):
            (tmp_path / "references/shots" / group / f"c{i}.md").write_text("x")
    a, b = sw.cards(2, tmp_path)
    assert len(a + b) == 9 and not set(a) & set(b)


def test_off_until_he_has_seen_a_full_video(monkeypatch):
    monkeypatch.delenv("GOLIDE_WRITTEN_SCENES", raising=False)
    cfg = json.loads((ROOT / "config/edit-engine.json").read_text())
    assert not sw.switched_on("long", {"written_scenes": {"long": False}}) and "written_scenes" in cfg
    monkeypatch.setenv("GOLIDE_WRITTEN_SCENES", "1")
    assert sw.switched_on("long", cfg)


def test_the_writers_machine_holds_no_other_keys():
    text = (ROOT / ".github/workflows/scene-edit.yml").read_text()
    write = text.split("\n  write:\n")[1].split("\n  deliver:\n")[0]
    names = {part.split("}")[0].strip() for part in write.split("secrets.")[1:]}
    assert names == {"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"}


def test_figures_nobody_said_are_found():
    pytest.importorskip("cv2")
    spec = importlib.util.spec_from_file_location("check_scenes", ROOT / "tools/check_scenes.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.unsaid("$4.20 an hour", "about $4.20 on the hour.") == []
    assert mod.unsaid("16 / 17", "it got sixteen out of 17") == []
    assert mod.unsaid("98% faster", "much faster") == ["98"]


def test_a_trial_stops_at_the_end_of_a_whole_scene():
    e, lines = _edit()
    e["captions"] = [{"start": 3, "end": 5}, {"start": 9, "end": 10}]
    todo, end = sw.cut_at(e, sw.beats(e, lines, WORDS), 12)
    assert end == 8.0 == e["duration"] and len(todo) == 1 and len(e["captions"]) == 1
    assert max(s["start"] + s["duration"] for s in e["scenes"]) == 8.0


def test_the_doctor_never_swaps_a_real_page_for_goli_in_a_written_video():
    from golide_engine.edit import doctor
    page = lambda a: {"type": "browser_shot", "start": a, "duration": 4, "data": {"image": "/x/01-full.png"}}
    e = {"format": "long", "duration": 12, "scenes": [page(0), page(4), {"type": "recipe_clip", "start": 8, "duration": 4, "data": {}}]}
    sources = [{"full": "/x/01-full.png", "title": "Something entirely different", "subject": "Zebra"}]
    assert [f["kind"] for f in doctor.examine(e, None, [], sources)]            # the old set: it still reads them
    e["scenes"][2]["data"]["written"] = True
    assert doctor.examine(e, None, [], sources) == []


def test_a_number_inside_a_real_picture_is_not_ours(tmp_path, monkeypatch):
    import cv2
    import numpy as np
    from tools import check_scenes
    (tmp_path / "public" / "real").mkdir(parents=True)
    cv2.imwrite(str(tmp_path / "public" / "real" / "r01.jpg"), np.zeros((40, 40, 3), np.uint8))
    monkeypatch.chdir(tmp_path)
    words = check_scenes.picture_words(lambda im: ([[None, "Rating 1349", 0.9]], None), {"real": [{"file": "r01.jpg"}]})
    assert check_scenes.unsaid("1349", words) == [] and check_scenes.unsaid("77", words) == ["77"]
