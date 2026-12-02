"""The storyboard check and repair (owner 2026-12-02, the AI Utopia Short: a black opening, a padlock for universal
income; "the fallback shouldn't even happen... I need quality")."""
import json
from types import SimpleNamespace

from golide_engine.edit import board_check, editor, pipeline


def _lines(texts):
    out, t = [], 0.0
    for i, text in enumerate(texts):
        words = [SimpleNamespace(text=w, start=t + 0.3 * k, end=t + 0.3 * k + 0.25) for k, w in enumerate(text.split())]
        out.append(SimpleNamespace(index=i, text=text, start=t, end=t + 0.3 * len(words), words=words, label="", emphasis=""))
        t += 0.3 * len(words) + 0.2
    return out


def _row(**kw):
    s = {k: None for k in editor.SCENE["required"]}
    s.update(goli_corner=False, poses=[], rows=[], items=[], shots=[], points=[], brands=[], parts3d=[], colors=[])
    s.update(kw)
    return s


def test_a_part_list_written_as_one_string_and_a_closeup_without_who_are_fixed_for_free():
    raw = {"scenes": [
        _row(type="recipe", first_line=0, last_line=0, recipe="xray", fill=json.dumps({
            "object": "protein", "build": "shell: sphere 0 0 0 1.5 1.1 0.8; core: sphere 0.2 0.1 0.4 0.7 0.6 0.6",
            "parts": [{"part": "core", "name": "3D shape", "note": "predicted"}], "flow": "data"})),
        _row(type="puppets", first_line=1, last_line=1, puppet=json.dumps({
            "cast": {"sleeper": {"skin": "light"}}, "shot": {"kind": "closeup", "chars": [{"id": "sleeper", "emotion": "tired"}]}}))]}
    notes = []
    assert board_check.free_fix(raw, notes) == 2
    assert json.loads(raw["scenes"][0]["fill"])["build"] == ["shell: sphere 0 0 0 1.5 1.1 0.8", "core: sphere 0.2 0.1 0.4 0.7 0.6 0.6"]
    shot = json.loads(raw["scenes"][1]["puppet"])["shot"]
    assert shot["who"] == "sleeper" and shot["emotion"] == "tired"


def test_broken_rows_are_found_with_their_exact_reasons():
    lines = _lines(["It's the year 2040", "Universal basic income for every citizen", "Many inputs become one",
                    "Your API key unlocks the door", "Layers of the stack"])
    raw = {"scenes": [
        _row(type="studio", first_line=0, last_line=0, screen_words="2040"),
        _row(type="metaphor", first_line=1, last_line=1, metaphor="unlock", label="Universal basic income"),
        _row(type="metaphor", first_line=2, last_line=2, metaphor="funnel", label="One"),
        _row(type="metaphor", first_line=3, last_line=3, metaphor="magnify", label="Key"),
        _row(type="recipe", first_line=4, last_line=4, recipe="glass", fill=json.dumps({"layers": [{"name": "a"}]}))]}
    looks = editor.looks_for(None, "short")
    found = board_check.problems(raw, lines, "short", looks, [], None)
    assert "hook" in found[0][0]
    assert any("PADLOCK" in w for w in found[1])
    assert any("funnel needs items" in w for w in found[2])
    assert 3 not in found
    assert any(w.startswith("glass fill") for w in found[4])


def test_unlock_stays_for_lines_about_access_and_never_for_money():
    lines = _lines(["Your API key unlocks the door", "Universal basic income for everyone"])
    raw = {"scenes": [_row(type="metaphor", first_line=0, last_line=0, metaphor="unlock", label="Access"),
                      _row(type="metaphor", first_line=1, last_line=1, metaphor="unlock", label="Universal basic income")]}
    edit = editor.build(raw, lines, 6.0, "long", [], None, [], [])
    kinds = [s["data"]["kind"] for s in edit["scenes"] if s["type"] == "metaphor"]
    assert kinds[0] == "unlock" and kinds[1] != "unlock"


def test_a_repair_answer_replaces_only_the_rows_asked_and_keeps_their_lines():
    raw = {"scenes": [_row(type="studio", first_line=0, last_line=0), _row(type="stat", first_line=1, last_line=2)]}
    answer = {"rows": [{"row": 1, "scene": _row(type="stat", first_line=7, last_line=9, value=200)},
                       {"row": 0, "scene": _row(type="photo", first_line=0, last_line=0)}]}
    assert board_check.apply(raw, answer, {1: ["stat needs value"]}) == [1]
    assert raw["scenes"][1]["value"] == 200 and (raw["scenes"][1]["first_line"], raw["scenes"][1]["last_line"]) == (1, 2)
    assert raw["scenes"][0]["type"] == "studio"
    assert board_check.repair_schema()["properties"]["rows"]["items"]["properties"]["scene"] is editor.SCENE


def test_a_block_that_cannot_be_made_is_reported_by_row_before_the_last_round(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "settings", lambda: {"recipes": {"enabled": False}})
    edit = {"look": "glass", "notes": [], "scenes": [
        {"type": "recipe_clip", "start": 0, "duration": 3, "_row": 4,
         "data": {"recipe": "xray", "brief": "x", "words": [], "fill": None, "fallback": None}}]}
    failed = {}
    pipeline._recipes(None, {"format": "short"}, tmp_path, "p", edit, "m", failed, final=False)
    assert edit["scenes"][0]["type"] == "recipe_clip" and "no fill" in failed[4][0]     # sent back, not replaced
    edit2 = {"look": "glass", "notes": [], "scenes": [
        {"type": "puppet_clip", "start": 0, "duration": 3, "_row": 2, "data": {"doc": {}, "text": "a", "words": [], "fallback": None}}]}
    monkeypatch.setattr("golide_engine.stickman.scene.make", lambda *a, **k: {"failed": "KeyError: 'who'"})

    class Runner:
        def run(self, pid, name, fn, attempts=1):
            fn()
    prod = SimpleNamespace(runner=Runner())
    pipeline._puppets(prod, {"format": "short"}, tmp_path, "p", edit2, failed, final=False)
    assert failed[2] and "who" in failed[2][0] and edit2["scenes"][0]["type"] == "puppet_clip"
    pipeline._puppets(prod, {"format": "short"}, tmp_path, "p", edit2, None, final=True)
    assert edit2["scenes"][0]["type"] == "host" and edit2["scenes"][0]["data"]["place"] == "studio"


def test_the_stand_in_is_always_a_picture_never_removed():
    lines = _lines(["Thousands of people marching in the street"])
    sc = {"type": "puppet_clip", "start": 0.0, "duration": 2.0, "data": {"fallback": None}}
    rep = editor.stand_in(sc, lines, [], None, [])
    assert rep["type"] == "host" and rep["data"]["place"] == "studio" and rep["data"]["words"]


def test_the_doctor_finds_goli_on_an_empty_stage_and_puts_a_picture_there():
    from golide_engine.edit import doctor
    lines = _lines(["It is the year 2040 and while you slept", "your AI doctor checked your blood"])
    edit = {"format": "short", "duration": 6.0, "look": "glass", "scenes": [
        {"type": "host", "start": 0.0, "duration": 6.0, "data": {"place": "side", "cues": [], "poses": []}},
        {"type": "photo", "start": 3.0, "duration": 3.0, "data": {"image": "x.png"}}]}
    found = doctor.empty_stage(edit)
    assert [f["gap"] for f in found] == [[0.0, 3.0]]
    doctor.treat(edit, found, lines, [], [], None)
    studio = [s for s in edit["scenes"] if s["type"] == "host" and s["data"].get("place") == "studio"]
    assert studio and studio[0]["start"] == 0.0 and doctor.empty_stage(edit) == []


def test_the_storyboard_is_written_sentence_by_sentence_and_a_broken_sentence_is_written_again():
    from golide_engine.edit import sentence_board
    lines = _lines(["It's the year 2040,", "and while you slept.", "Universal basic income for everyone."])
    assert sentence_board.sentences(lines) == [(0, 1), (2, 2)]
    calls = []

    def ask(ins, body, schema, tokens, stage):
        calls.append(stage)
        if stage == "edit-plan-rows":
            return {"plan": [{"named": "2040", "proof": "a city", "block": "puppets"},
                             {"named": "UBI", "proof": "coins", "block": "metaphor"}]}
        if stage.startswith("edit-sentence-0"):
            assert "WRITE NOW: sentence 0, lines 0-1" in body and "Universal basic" not in body.split("WRITE NOW")[1]
            return {"scenes": [_row(type="puppets", first_line=0, last_line=1, puppet=json.dumps(
                {"cast": {"a": {"skin": "tan"}}, "shot": {"kind": "skyline", "tag": "2040"}}))]}
        if stage == "edit-sentence-1-0":
            return {"scenes": [_row(type="metaphor", first_line=2, last_line=2, metaphor="unlock", label="UBI")]}
        assert "PADLOCK" in body                       # the reason goes back with the second try
        return {"scenes": [_row(type="metaphor", first_line=2, last_line=2, metaphor="stack", label="UBI",
                                items=["Every month", "Everyone"])]}

    raw = sentence_board.write(ask, "BASE", "RULES", lines, "short", editor.looks_for(None, "short"), [], None,
                               log=lambda x: None)
    assert calls == ["edit-plan-rows", "edit-sentence-0-0", "edit-sentence-1-0", "edit-sentence-1-1"]
    assert [r["first_line"] for r in raw["plan"]] == [0, 2]
    assert [s["type"] for s in raw["scenes"]] == ["puppets", "metaphor"] and raw["scenes"][1]["metaphor"] == "stack"

def test_a_second_number_card_in_a_short_is_sent_back():
    lines = _lines(["It maps 200 million proteins", "and pays 1000 dollars a month"])
    raw = {"scenes": [_row(type="stat", first_line=0, last_line=0, value=200),
                      _row(type="stat", first_line=1, last_line=1, value=1000)]}
    found = board_check.problems(raw, lines, "short", editor.looks_for(None, "short"), [], None)
    assert 0 not in found and "one number card" in found[1][0]
