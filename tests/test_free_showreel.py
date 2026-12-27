from types import SimpleNamespace as N

from golide_engine.edit.editor import free_showreel


def _lines(text: str, t0: float = 0.0, step: float = 0.3):
    ws = []
    for i, w in enumerate(text.split()):
        ws.append(N(text=w, start=t0 + i * step, end=t0 + i * step + 0.25))
    return [N(words=ws)]


def test_offer_line_replays_the_real_3d_blocks():
    text = ("first part here. robots everywhere now. thanks. And the 3D blocks you just saw are free on our website, "
            "golidee.com, the link is in the description.")
    lines = _lines(text)
    scenes = [
        {"type": "object3d", "start": 0.0, "duration": 1.0, "data": {"object": "robot", "at": 0.5}},
        {"type": "metaphor", "start": 1.0, "duration": 1.0, "data": {"kind": "scales"}},
        {"type": "recipe_clip", "start": 2.0, "duration": 1.0, "data": {"recipe": "layers"}},
        {"type": "metaphor", "start": 2.8, "duration": 4.0, "data": {"kind": "cloud"}},   # the old pick on the line
    ]
    out = free_showreel(scenes, lines, [])
    recap = [s for s in out if s.get("_recap")]
    assert recap and all(s["type"] == "object3d" for s in recap)
    assert recap[0]["data"]["object"] == "robot"            # the video's own 3D model first, then ours
    assert not any(s["type"] == "recipe_clip" and s.get("_recap") for s in out)
    words = lines[0].words
    i = next(k for k, w in enumerate(words) if w.text == "3D")
    assert recap[0]["start"] <= words[i].start + 0.01


def test_no_offer_line_changes_nothing():
    scenes = [{"type": "metaphor", "start": 0.0, "duration": 1.0, "data": {}}]
    assert free_showreel(scenes, _lines("nothing to see here at all."), []) == scenes


def test_on_a_short_the_subscribe_button_never_lies_over_the_3d_block():
    from golide_engine.edit.editor import _button_off_the_showreel
    press = {"place": "lower", "subscribe": True, "poses": [{"pose": "point_up", "at": 0}], "cues": []}
    scenes = [{"type": "host", "start": 50.0, "duration": 1.4, "data": {"place": "studio", "words": "Follow for more", "cues": [[0, "a"]]}},
              {"type": "host", "start": 51.4, "duration": 2.3, "data": dict(press)}]
    first, last = _button_off_the_showreel(scenes, 51.4, 53.7)
    assert first["data"]["subscribe"] and first["data"]["place"] == "lower" and not first["data"].get("words")
    assert "subscribe" not in last["data"] and last["data"]["place"] == "lower"
    long = [{"type": "host", "start": 51.4, "duration": 2.3, "data": dict(press, place="full")}]
    assert _button_off_the_showreel(long, 51.4, 53.7) == long           # a long video has its own side for the button
