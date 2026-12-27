"""The shot library (owner 2026-12-26): every shot in the catalogue is made, every made shot is in the catalogue and is looked at on the stand-in."""
import json
import re
from pathlib import Path

from golide_engine.goclip import library_edit as L

ROOT = Path(__file__).resolve().parents[1] / "remotion/library"
CATALOG = {k: v for k, v in json.loads((ROOT / "catalog.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}


def test_catalogue_and_shots_are_the_same():
    table = (ROOT / "Library.tsx").read_text(encoding="utf-8").split("export const SHOTS", 1)[1].split("};", 1)[0]
    made = set(re.findall(r"(\w+): (?:footage|number|name|versus|moments)\.", table))
    assert made - {"plain"} == set(CATALOG)


def test_every_shot_is_checked_on_the_stand_in():
    kinds = (ROOT.parents[1] / "tools/library_stills.py").read_text(encoding="utf-8").split("KIND = ", 1)[1].split("FACES", 1)[0]
    assert all(f'"{name}"' in kinds for name in CATALOG)


def test_every_kind_has_a_shot_that_needs_no_face():
    kinds = {k for v in CATALOG.values() for k in v["kinds"]}
    assert {"list", "trend", "phrase", "number", "percent", "logo", "photo", "versus", "change"} <= kinds
    for kind in kinds:
        assert any(kind in v["kinds"] and v.get("needs") not in ("face", "noface") for v in CATALOG.values()), kind


def test_shots_name_their_recipe_and_length():
    assert all(v["least"] >= 1.2 and "/" in v["from"] for v in CATALOG.values())


FACE = {"x": 540, "y": 700, "h": 380}
TRACK = [(i * .4, (540, 700, 380)) for i in range(120)]


def number(at, value=900, **more):
    return {"type": "number", "items": [{"text": "", "at": at}], "value": value, "prefix": "$", "from": at - .3, "to": at + 2.7, "view": "split", **more}


def said(n):
    return [{"text": "word" + ("." if i % 9 == 8 else ""), "start": i * .35, "end": i * .35 + .3} for i in range(n)]


def test_no_shot_comes_twice_while_another_can_show_it():
    blocks = [number(5 + 6 * i, 900 + i) for i in range(4)]
    made = [s["shot"] for s in L.scenes(blocks, said(100), [1.0] * 100, 35, TRACK, 0) if s.get("block")]
    assert len(made) == 4 == len(set(made))
    more = [s["shot"] for s in L.scenes([number(4 + 4 * i, 900 + i) for i in range(7)], said(100), [1.0] * 100, 35, TRACK, 0) if s.get("block")]
    assert all(a != b for a, b in zip(more, more[1:]))


def test_without_a_face_only_shots_that_need_none():
    for b in (number(5), {"type": "phrase", "items": [{"text": "a", "at": 5}] * 4}, {"type": "picture", "items": [{"text": "Apple", "at": 5}], "mark": "M0"}):
        assert not any(CATALOG[n].get("needs") == "face" for n in CATALOG if L.fits(n, b, 3, None))


def test_the_scenes_cover_the_clip_without_holes():
    loud = [2.0 if i % 11 == 10 else 1.0 for i in range(100)]
    made = L.scenes([number(8), number(20, 41, prefix="", suffix="%")], said(100), loud, 35, TRACK, 0)
    assert made[0]["from"] == 0 and made[-1]["to"] == 35 and all(a["to"] == b["from"] for a, b in zip(made, made[1:]))
    assert next(s["shot"] for s in made if s.get("block", {}).get("suffix")) in ("needle", "dots")
    strong = [i for i, s in enumerate(made) if s["shot"] in ("crash", "whip")]
    assert strong and all(b - a >= 2 for a, b in zip(strong, strong[1:]))


def test_there_is_one_editor_for_customers():
    root = ROOT.parents[1]
    assert not (root / "remotion/auto").exists() and "library_edit import PRO, edit" in (root / "src/golide_engine/goclip/auto_edit.py").read_text(encoding="utf-8")
    assert "library:" not in (root / "worker/goclip-saas.js").read_text(encoding="utf-8").split("export const SWITCHES", 1)[1].split("};", 1)[0]


def test_his_face_is_read_per_scene():
    track = [(i * .4, (540, 700, 380) if i < 20 else None) for i in range(60)]
    assert L.face_in(track, 1, 5) == FACE and L.face_in(track, 12, 16) is None and L.face_in(track, 6, 14) is None


def test_a_long_quiet_stretch_takes_one_of_his_own_lines():
    words, t = [], 0.0
    for text in ("So here is the thing. " "People keep buying these heavy headsets. " "And then they never wear them again. " "The weight sits right on your face. " "Maybe the next one gets it right. ") .split() * 2:
        words.append({"text": text, "start": round(t, 2), "end": round(t + .3, 2)}); t += .38
    got = L.own_lines([], words, [1.0] * len(words), t, TRACK)
    assert got and all(b["type"] == "phrase" and b["from"] >= 3.2 for b in got) and all(b["from"] - a["to"] >= 0.39 for a, b in zip(got, got[1:]))
    alone = L.own_lines([], words, [1.0] * len(words), t, [])               # he is not in the picture: only a line that a shot without a face can hold
    assert all(L.pick(b, b["to"] - b["from"], None, [], 0) for b in alone)


def test_free_gets_the_small_set_and_every_kind():
    free = {n for n, v in CATALOG.items() if v.get("free")}
    assert 8 <= len(free) < len(CATALOG)
    assert {"list", "trend", "phrase", "number", "logo", "photo", "versus", "change"} <= {k for n in free for k in CATALOG[n]["kinds"]}
    made = L.scenes([number(5), number(12, 40), number(20, 77)], said(100), [1.0] * 100, 35, TRACK, 0, "free")
    assert {s["shot"] for s in made} - {"plain"} <= free


def test_a_face_that_is_close_never_gets_words_on_it():
    close = {"x": 540, "y": 640, "h": 775}
    b = {"type": "phrase", "items": [{"text": "a", "at": 5}] * 4}
    assert not any(L.fits(n, b, 3, close) for n in ("freeze", "comic")) and L.pick(b, 3, close, [], 0)


def test_the_sounds_are_there_and_under_the_voice(tmp_path):
    import wave
    import numpy as np
    out = L.sounds([{"from": 0, "to": 2, "shot": "plain"}, {"from": 2, "to": 5, "shot": "slam", "block": number(2.5)}, {"from": 5, "to": 8, "shot": "flashphoto", "block": {"items": [{"at": 5.1}]}}], 8, tmp_path / "s.wav")
    data = np.frombuffer(wave.open(str(out)).readframes(10 ** 7), dtype="<i2") / 32768
    assert abs(data[:48000]).max() < 1e-3 < abs(data[2 * 48000:3 * 48000]).max() < .4 and abs(data[5 * 48000:6 * 48000]).max() > .02


def test_a_line_is_shown_to_its_end():
    words = [{"text": t, "start": i * .3, "end": i * .3 + .25} for i, t in enumerate("And yes. Not all the weight has to be in the part that's on your face. Good.".split())]
    cut = {"type": "phrase", "items": [{"text": w["text"], "at": w["start"]} for w in words[2:12]], "key": 3}
    assert L.whole_line(cut, words) is None                            # 14 words to its end: more than a shot holds
    short = {"type": "phrase", "items": [{"text": w["text"], "at": w["start"]} for w in words[12:14]], "key": 0}
    assert L.whole_line(short, words) is None or L.whole_line(short, words)["items"][-1]["text"] == "face"


def test_a_range_is_never_shown_as_one_figure():
    words = [{"text": t, "start": i * .3, "end": i * .3 + .25} for i, t in enumerate("They are 55 to 60 degrees wide. It went from 99 to 349 dollars.".split())]
    got = L.whole_range({"type": "number", "items": [{"text": "", "at": words[4]["start"]}], "value": 60, "prefix": ""}, words)
    assert got["prefix"] == "55\u2013" and got["items"][0]["at"] == words[2]["start"]
    assert L.whole_range({"type": "number", "items": [{"text": "", "at": words[11]["start"]}], "value": 349, "prefix": "$"}, words)["prefix"] == "$"


def test_pro_has_shots_and_captions_of_its_own():
    pro = {n for n, v in CATALOG.items() if v.get("pro")}
    assert len(pro) >= 8 and not any(CATALOG[n].get("free") for n in pro)
    made = L.scenes([number(5), number(12, 40), number(20, 77)], said(100), [1.0] * 100, 35, TRACK, 0, "starter")
    assert not {s["shot"] for s in made} & pro
    for kind in ("list", "trend", "phrase", "number", "logo", "photo", "versus", "change"):
        assert any(kind in v["kinds"] and L.may(n, "starter") for n, v in CATALOG.items()), kind
    words = [{"text": t, "start": i * .3, "end": i * .3 + .25} for i, t in enumerate("So the Vision Pro costs 3500 dollars, and nobody wants it.".split())]
    caps = L.captions_pro(words, 4, [1.0] * len(words))
    assert [w["text"] for c in caps for w in c["words"]][0] == "So" and all(sum(bool(w.get("key")) for w in c["words"]) <= 1 for c in caps)
    assert any(w.get("key") and w["text"] in ("3500", "Vision") for c in caps for w in c["words"])


def test_the_camera_follows_him_only_when_he_moves():
    still = L.path_in(TRACK, 2, 6, FACE)
    assert len({(x, y) for _, x, y in still}) == 1
    walks = [(i * .4, (300 + 40 * i, 700, 380)) for i in range(12)]
    got = L.path_in(walks, 0, 4, {"x": 500, "y": 700, "h": 380})
    assert got[-1][1] - got[0][1] > 150 and L.path_in(walks, 0, 4, None) is None


def test_one_graphic_is_swapped_or_taken_out_and_the_rest_stays():
    import pytest
    face = {"x": 540, "y": 700, "h": 300}
    block = {"type": "phrase", "items": [{"text": w, "at": 4 + i * .2} for i, w in enumerate("size and weight".split())]}
    was = {"tier": "pro", "look": "sky", "scenes": [{"from": 0, "to": 4, "shot": "plain", "zoom": 1, "push": 0, "face": face},
           {"from": 4, "to": 7, "shot": "stack", "zoom": 1, "push": 0, "face": face, "block": block}, {"from": 7, "to": 9.5, "shot": "halo", "zoom": 1, "push": 0, "face": face}]}
    assert [s["what"] for s in L.shots_of(was)] == ["Words: size and weight", "Frame effect"]
    seen, now = {"stack"}, was
    for _ in range(3):
        now = L.change(now, "swap:4.0")
        s = now["scenes"][1]
        assert s["block"] == block and L.fits(s["shot"], block, 3, face)
        seen.add(s["shot"])
    assert len(seen) >= 3 and was["scenes"][1]["shot"] == "stack"
    out = L.change(was, "remove:4.0")
    assert out["scenes"][1]["shot"] == "plain" and "block" not in out["scenes"][1] and out["scenes"][2] == was["scenes"][2]
    with pytest.raises(ValueError):
        L.change(was, "swap:12")


def test_a_kept_project_holds_the_plan_and_its_pictures_not_the_clip(tmp_path):
    import tarfile
    folder = tmp_path / "w" / "public"; folder.mkdir(parents=True)
    for f in ("clip.mp4", "Cap.ttf", "p0.jpg"):
        (folder / f).write_bytes(b"x")
    assert sorted(tarfile.open(L.keep({"scenes": []}, folder, tmp_path / "p.tgz")).getnames()) == ["plan.json", "public/p0.jpg"]


def test_his_own_picture_is_shown_when_its_name_is_said_and_can_take_a_graphics_place(tmp_path):
    from PIL import Image
    Image.new("RGB", (2400, 1200), "white").save(tmp_path / "up", "PNG")
    words = [{"text": w, "start": i * .4, "end": i * .4 + .3} for i, w in enumerate("open the shop page now and look at it".split())]
    kit = [{"id": "ab" * 8, "name": "Shop page", "file": tmp_path / "up"}, {"id": "cd" * 8, "name": "Invoice", "file": tmp_path / "up"}]
    (tmp_path / "public").mkdir()
    got = L.own_pictures(words, kit, tmp_path / "public")
    assert len(got) == 1 and got[0]["items"][0]["at"] == .8 and got[0]["own"] and Image.open(tmp_path / "public" / got[0]["src"]).size == (1600, 800)
    was = {"tier": "pro", "scenes": [{"from": 1, "to": 4, "shot": "stack", "face": None, "block": {"type": "phrase", "items": [{"text": "x", "at": 1}]}}]}
    now = L.change(was, "picture:1.0:" + "ab" * 8, "Shop page")["scenes"][0]
    assert now["block"]["src"] == got[0]["src"] and "photo" in L.CATALOG[now["shot"]]["kinds"]


def test_the_second_version_says_the_same_at_the_same_moments_with_other_shots_and_another_look():
    b = lambda t: {"type": "phrase", "items": [{"text": w, "at": t + i * .2} for i, w in enumerate("size and weight".split())]}
    was = {"tier": "pro", "look": "sky", "scenes": [{"from": 0, "to": 3, "shot": "plain", "face": None}, {"from": 3, "to": 6, "shot": "stack", "face": None, "block": b(3)}, {"from": 6, "to": 9, "shot": "marker", "face": None, "block": b(6)}]}
    now = L.change(was, "second")
    assert now["look"] != "sky" and [(s["from"], s["to"], s.get("block")) for s in now["scenes"]] == [(s["from"], s["to"], s.get("block")) for s in was["scenes"]]
    shots = [s["shot"] for s in now["scenes"]]
    assert shots[0] == "plain" and shots[1] != "stack" and shots[2] != "marker" and shots[1] != shots[2]


def test_the_customers_machine_gets_every_folder_it_copies():
    root = Path(__file__).resolve().parents[1]
    ignore = next(p for p in (root / "runner/Dockerfile.dockerignore", root / ".dockerignore") if p.exists()).read_text().split()
    copied = [w for line in (root / "runner/Dockerfile").read_text().splitlines() if line.startswith("COPY ") for w in line.split()[1:-1]]
    assert all(any(c == i[1:] or c.startswith(i[1:] + "/") for i in ignore if i.startswith("!")) for c in copied), "a folder the Dockerfile copies is on the ignore list"


def test_the_sales_page_counts_the_shots_right():
    """golidee.com/goclip says 11, 21 and 32 graphic styles (the site's app/goclip/page.tsx EDIT): change both together."""
    assert [sum(L.may(n, plan) for n in L.CATALOG) for plan in ("free", "starter", "pro")] == [11, 21, 32]
